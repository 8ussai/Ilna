from datetime import timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from backend.accounts.models import User
from backend.config import ALGORITHM, SECRET_KEY, admin_oauth2_scheme, oauth2_scheme
from backend.core.security import ADMIN_SCOPE
from backend.core.session_cookie import request_token
from backend.database import get_db

# the detail the frontend looks for to show "your account has been suspended"
ACCOUNT_SUSPENDED = "Account suspended"
# a test account the admin turned off; the frontend says so instead of "suspended"
TEST_ACCOUNT_OFF = "Test account turned off"
# posting, replying, voting and Contact us aren't open to test accounts
TEST_ACCOUNT_NOT_ALLOWED = "Test accounts can't do this"


# the student login a request carries, from the Authorization header or the login cookie; 401 without one.
# oauth2_scheme is only read here so the docs page keeps its Authorize button
def get_login_token(request: Request, _header: Optional[str] = Depends(oauth2_scheme)) -> str:
    token = request_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return token


# the 401 for a login that's broken, expired or ended
def _invalid_login() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _student_token_payload(token: str) -> dict:
    """The token's claims if it's a valid student login (with a numeric user id); 401 otherwise.
    An admin login isn't a student login."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise _invalid_login()
    user_id = payload.get("sub")
    if user_id is None or payload.get("scope") == ADMIN_SCOPE or not str(user_id).isdigit():
        raise _invalid_login()
    return payload


# the logged-in student from the token; refuses bad, old, admin, banned and turned-off logins
def get_current_user(token: str = Depends(get_login_token), db: Session = Depends(get_db)) -> User:

    payload = _student_token_payload(token)
    user = db.query(User).filter(User.id == int(payload["sub"])).first()

    # the hidden admin account is never used as a student login
    if user is None or user.is_system:
        raise _invalid_login()

    # a login from before the last password change is over; tokens from before iat existed count as older
    if user.password_changed_at:
        changed = int(user.password_changed_at.replace(tzinfo=timezone.utc).timestamp())
        issued = payload.get("iat")
        if not isinstance(issued, (int, float)) or issued < changed:
            raise _invalid_login()

    # checked on every request, so a ban logs the student out right away; the app shows the suspended notice
    if user.is_banned:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=ACCOUNT_SUSPENDED)
    # the same for a test account the admin turned off
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=TEST_ACCOUNT_OFF)

    return user


def get_full_user(user: User = Depends(get_current_user)) -> User:
    """get_current_user, but test accounts are refused: for posting, replying, voting and Contact us."""
    if user.is_test:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=TEST_ACCOUNT_NOT_ALLOWED)
    return user


def get_admin(token: str = Depends(admin_oauth2_scheme)) -> None:
    """Lets a request through only with a valid admin login from /admin/verify-code."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        payload = {}
    if payload.get("scope") != ADMIN_SCOPE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin login required",
            headers={"WWW-Authenticate": "Bearer"},
        )
