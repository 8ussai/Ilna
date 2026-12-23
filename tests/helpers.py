"""Helpers the tests share. Imported after conftest.py has pointed the app at the test data folder."""

import time

from jose import jwt

from backend.accounts.models import User
from backend.config import ALGORITHM, SECRET_KEY
from backend.core.catalog import CATALOG
from backend.core.security import create_access_token, create_admin_token, get_password_hash

PASSWORD = "Passw0rd!"
# bcrypt is slow on purpose, so the shared test password is hashed once
PASSWORD_HASH = get_password_hash(PASSWORD)

# a valid country / university / college / major from the catalog, and the university's student domain
_COUNTRY = CATALOG["countries"][0]
_UNIVERSITY = _COUNTRY["universities"][0]
_COLLEGE = _UNIVERSITY["colleges"][0]
CATALOG_PICK = {
    "country": _COUNTRY["id"],
    "university": _UNIVERSITY["id"],
    "college": _COLLEGE["id"],
    "major": _COLLEGE["majors"][0]["id"],
}
STUDENT_DOMAIN = _UNIVERSITY["domain"]
# the same country, another university: for blogs and shares that reach only one university
_OTHER_UNIVERSITY = next(u for u in _COUNTRY["universities"] if u["id"] != _UNIVERSITY["id"])
OTHER_UNIVERSITY_PICK = {
    "country": _COUNTRY["id"],
    "university": _OTHER_UNIVERSITY["id"],
    "college": _OTHER_UNIVERSITY["colleges"][0]["id"],
    "major": _OTHER_UNIVERSITY["colleges"][0]["majors"][0]["id"],
}

# what the app would have emailed, and the AI jobs it would have started (conftest.py fills these)
outbox: list = []
queued_jobs: list = []


def auth(user: User) -> dict:
    """Headers that log a request in as the user."""
    return {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}


def admin_auth() -> dict:
    """Headers that log a request in as the admin."""
    return {"Authorization": f"Bearer {create_admin_token()}"}


def last_code() -> str:
    """The 6-digit code in the newest email (its subject ends with it)."""
    return outbox[-1]["Subject"].rsplit(" ", 1)[-1]


def old_auth(user: User, seconds_ago: int) -> dict:
    """Headers with a login made seconds_ago, to check a password change ends older logins."""
    issued = int(time.time()) - seconds_ago
    token = jwt.encode({"sub": str(user.id), "iat": issued, "exp": issued + 3600}, SECRET_KEY, algorithm=ALGORITHM)
    return {"Authorization": f"Bearer {token}"}
