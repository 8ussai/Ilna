import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import update
from sqlalchemy.orm import Session

from backend import config
from backend.admin.models import AdminCode, AdminLog
from backend.admin.schemas import (
    AdminCodeRequest,
    AdminCodeVerify,
    AdminSession,
    AdminToken,
)
from backend.core import rate_limit
from backend.core.code_tries import take_code_try
from backend.core.dependencies import get_admin
from backend.core.email import send_admin_code_email, smtp_configured
from backend.core.security import create_admin_token, get_password_hash, verify_password
from backend.database import SessionLocal, get_db, utc_now

router = APIRouter()


logger = logging.getLogger(__name__)


# the same reply whether or not the email is the admin's, so the form can't be used to find it out
CODE_REQUESTED = {"detail": "If that is the admin email, a code was sent."}


# whether this is the admin's email, compared in constant time
def _is_admin_email(email: str) -> bool:
    return bool(config.ADMIN_EMAIL) and secrets.compare_digest(
        email.strip().lower().encode(), config.ADMIN_EMAIL.encode()
    )


def _send_admin_code() -> None:
    """Makes and emails a new code unless one went out within the cooldown.
    Runs after the response, so a right and a wrong email take the same time to answer."""
    db = SessionLocal()
    try:
        now = utc_now()
        latest = db.query(AdminCode).order_by(AdminCode.id.desc()).first()
        if latest and now - latest.sent_at < timedelta(seconds=config.OTP_RESEND_COOLDOWN_SECONDS):
            return

        code = f"{secrets.randbelow(1_000_000):06d}"
        try:
            send_admin_code_email(code)
        except (smtplib.SMTPException, OSError):
            logger.exception("Couldn't send the admin login code")
            return

        # only the newest code counts, so older ones are dropped
        db.query(AdminCode).delete()
        db.add(
            AdminCode(
                code_hash=get_password_hash(code),
                sent_at=now,
                expires_at=now + timedelta(minutes=config.OTP_EXPIRE_MINUTES),
                attempts=0,
            )
        )
        db.commit()
    finally:
        db.close()


# emails a login code if this is the admin's email; answers the same either way
@router.post("/request-code", status_code=status.HTTP_202_ACCEPTED)
def request_code(data: AdminCodeRequest, request: Request, background_tasks: BackgroundTasks):
    rate_limit.hit(f"email:{rate_limit.client_ip(request)}", config.EMAIL_SENDS_PER_IP, config.AUTH_RATE_WINDOW_SEC)
    if not smtp_configured():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Email isn't set up")
    if _is_admin_email(data.email):
        background_tasks.add_task(_send_admin_code)
    return CODE_REQUESTED


# logs the admin in with the emailed code
@router.post("/verify-code", response_model=AdminToken)
def verify_code(data: AdminCodeVerify, request: Request, db: Session = Depends(get_db)):
    rate_limit.hit(f"code:{rate_limit.client_ip(request)}", config.CODE_TRIES_PER_IP, config.AUTH_RATE_WINDOW_SEC)
    wrong_code = HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Wrong code")
    # a wrong email gets the wrong-code answer and doesn't use up the admin's tries
    if not _is_admin_email(data.email):
        raise wrong_code

    latest = db.query(AdminCode).order_by(AdminCode.id.desc()).first()
    if not latest or not latest.code_hash or utc_now() > latest.expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Code expired")
    if latest.attempts >= config.OTP_MAX_ATTEMPTS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Too many attempts")
    code_hash = latest.code_hash
    if not take_code_try(db, AdminCode, latest.id, AdminCode.attempts):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Too many attempts")

    if not verify_password(data.code.strip(), code_hash):
        raise wrong_code

    # a code works once: cleared in one UPDATE, so the same code sent twice at once logs in only one of them
    used = db.execute(
        update(AdminCode)
        .where(AdminCode.id == latest.id, AdminCode.code_hash == code_hash)
        .values(code_hash=None)
        .execution_options(synchronize_session=False)
    ).rowcount
    if used != 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Code expired")
    db.add(AdminLog(action="login"))
    db.commit()

    return AdminToken(
        access_token=create_admin_token(),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=config.ADMIN_SESSION_MINUTES),
    )


@router.get("/session", response_model=AdminSession, dependencies=[Depends(get_admin)])
def get_session():
    """Lets the panel check its saved login is still good."""
    return AdminSession(email=config.ADMIN_EMAIL)
