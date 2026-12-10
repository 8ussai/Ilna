from datetime import datetime, timezone
from typing import Optional

from fastapi import Request, Response
from jose import jwt

from backend.config import ACCESS_TOKEN_EXPIRE_MINUTES

# The student login is kept in this cookie. HttpOnly, so the site's scripts (and anything injected into them)
# can't read it; SameSite=Strict, so other sites' pages can't send it; Secure, so it only goes over HTTPS
# (browsers count http://localhost as secure, so development works too).
LOGIN_COOKIE = "ilna_login"


# saves a login token in the cookie, for as long as the token lasts
def set_login_cookie(response: Response, token: str) -> None:
    exp = jwt.get_unverified_claims(token).get("exp")
    if isinstance(exp, (int, float)):
        max_age = max(0, int(exp - datetime.now(timezone.utc).timestamp()))
    else:
        max_age = ACCESS_TOKEN_EXPIRE_MINUTES * 60
    response.set_cookie(LOGIN_COOKIE, token, max_age=max_age, path="/", secure=True, httponly=True, samesite="strict")


# ends the login in this browser
def clear_login_cookie(response: Response) -> None:
    response.delete_cookie(LOGIN_COOKIE, path="/", secure=True, httponly=True, samesite="strict")


# the login a request carries: the Authorization header (API tools, the docs page) or else the cookie (the site)
def request_token(request: Request) -> Optional[str]:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer ") and auth[7:].strip():
        return auth[7:].strip()
    return request.cookies.get(LOGIN_COOKIE) or None
