"""Sign-up, login, the login cookie, password changes and resets, and the limits on guessing."""

from backend import config
from backend.accounts.models import User
from backend.core.session_cookie import LOGIN_COOKIE
from tests.helpers import (
    CATALOG_PICK,
    PASSWORD,
    STUDENT_DOMAIN,
    admin_auth,
    auth,
    last_code,
    old_auth,
    outbox,
)

NEW_PASSWORD = "N3wPassw0rd!"


# the sign-up form for a new student
def signup(**fields) -> dict:
    return {
        "username": "newstudent",
        "first_name": "New",
        "last_name": "Student",
        "email": f"new@{STUDENT_DOMAIN}",
        "password": PASSWORD,
        **CATALOG_PICK,
        **fields,
    }


# logs in through the form, as the site does
def login(client, identifier: str, password: str = PASSWORD):
    return client.post("/auth/login", data={"username": identifier, "password": password})


# --- sign-up ---


def test_sign_up_emails_a_code_that_verifies_and_logs_in(client, db):
    response = client.post("/auth/register", json=signup())
    assert response.status_code == 201
    assert len(outbox) == 1 and outbox[0]["To"] == f"new@{STUDENT_DOMAIN}"

    response = client.post("/auth/verify-otp", json={"email": f"new@{STUDENT_DOMAIN}", "code": last_code()})
    assert response.status_code == 200
    assert client.get("/auth/me").json()["username"] == "newstudent"
    assert db.query(User).filter_by(username="newstudent").one().is_verified


def test_sign_up_refuses_an_email_from_another_domain(client):
    response = client.post("/auth/register", json=signup(email="someone@gmail.com"))
    assert response.status_code == 422
    assert outbox == []


def test_sign_up_refuses_a_weak_password(client):
    assert client.post("/auth/register", json=signup(password="password")).status_code == 422


def test_sign_up_refuses_reserved_usernames(client):
    assert client.post("/auth/register", json=signup(username="testuser5")).status_code == 422
    assert client.post("/auth/register", json=signup(username="the_author")).status_code == 422


def test_sign_up_refuses_a_verified_email_or_a_taken_username(client, make_user):
    taken = make_user()
    assert client.post("/auth/register", json=signup(email=taken.email)).json()["detail"] == "Email already used"
    assert client.post("/auth/register", json=signup(username=taken.username)).json()["detail"] == (
        "Username already taken"
    )


def test_a_wrong_code_is_refused_and_tries_run_out(client):
    client.post("/auth/register", json=signup())
    email = f"new@{STUDENT_DOMAIN}"
    right_code = last_code()
    wrong_code = "000000" if right_code != "000000" else "111111"

    for _ in range(config.OTP_MAX_ATTEMPTS):
        assert client.post("/auth/verify-otp", json={"email": email, "code": wrong_code}).json()["detail"] == (
            "Invalid code"
        )
    response = client.post("/auth/verify-otp", json={"email": email, "code": right_code})
    assert response.json()["detail"] == "Too many attempts"


def test_an_unverified_account_cant_log_in(client, make_user):
    user = make_user(is_verified=False)
    response = login(client, user.username)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "email_not_verified"


# --- login ---


def test_login_sets_an_httponly_cookie(client, make_user):
    user = make_user()
    response = login(client, user.username)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{LOGIN_COOKIE}=")
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=strict" in cookie
    assert client.get("/auth/me").json()["id"] == user.id


def test_login_works_with_email_or_any_case_username(client, make_user):
    user = make_user(username="khaled05")
    assert login(client, user.email).status_code == 200
    assert login(client, "Khaled05").status_code == 200


def test_login_refuses_a_wrong_password_or_unknown_account(client, make_user):
    user = make_user()
    assert login(client, user.username, "Wr0ngPassword!").status_code == 401
    assert login(client, "nobody").status_code == 401


def test_the_hidden_admin_account_cant_log_in(client):
    assert login(client, config.ADMIN_USERNAME).status_code == 401


def test_a_banned_student_is_refused_at_login_and_on_every_request(client, make_user):
    user = make_user(is_banned=True)
    assert login(client, user.username).json()["detail"] == "Account suspended"
    assert client.get("/auth/me", headers=auth(user)).status_code == 403


def test_logout_clears_the_cookie(client, make_user):
    login(client, make_user().username)
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/auth/me").status_code == 401


def test_requests_without_a_login_are_refused(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_an_admin_login_isnt_a_student_login(client):
    assert client.get("/auth/me", headers=admin_auth()).status_code == 401


# --- guessing limits ---


def test_an_account_locks_after_too_many_wrong_passwords(client, make_user):
    user = make_user()
    for _ in range(config.ACCOUNT_LOGIN_FAILURES):
        assert login(client, user.username, "Wr0ngPassword!").status_code == 401
    # even the right password waits now
    response = login(client, user.username)
    assert response.status_code == 429
    assert "retry-after" in response.headers


def test_a_right_password_clears_the_failed_count(client, make_user):
    user = make_user()
    for _ in range(config.ACCOUNT_LOGIN_FAILURES - 1):
        login(client, user.username, "Wr0ngPassword!")
    assert login(client, user.username).status_code == 200
    assert login(client, user.username, "Wr0ngPassword!").status_code == 401


def test_logins_from_one_address_are_limited(client, make_user, monkeypatch):
    monkeypatch.setattr(config, "LOGIN_TRIES_PER_IP", 3)
    user = make_user()
    for _ in range(3):
        assert login(client, user.username).status_code == 200
    assert login(client, user.username).status_code == 429


def test_the_limit_uses_cloudflares_visitor_address(client, make_user, monkeypatch):
    monkeypatch.setattr(config, "LOGIN_TRIES_PER_IP", 1)
    user = make_user()
    form = {"username": user.username, "password": PASSWORD}
    assert client.post("/auth/login", data=form, headers={"CF-Connecting-IP": "1.1.1.1"}).status_code == 200
    assert client.post("/auth/login", data=form, headers={"CF-Connecting-IP": "2.2.2.2"}).status_code == 200
    assert client.post("/auth/login", data=form, headers={"CF-Connecting-IP": "1.1.1.1"}).status_code == 429


# --- changing and resetting the password ---


def test_changing_the_password_ends_older_logins(client, make_user):
    user = make_user()
    response = client.post(
        "/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=old_auth(user, seconds_ago=10),
    )
    assert response.status_code == 204
    assert client.get("/auth/me", headers=old_auth(user, seconds_ago=10)).status_code == 401
    assert login(client, user.username, NEW_PASSWORD).status_code == 200
    assert outbox[-1]["Subject"] == "Your ILNA password was changed"


def test_changing_the_password_needs_the_current_one(client, make_user):
    user = make_user()
    response = client.post(
        "/auth/change-password",
        json={"current_password": "Wr0ngPassword!", "new_password": NEW_PASSWORD},
        headers=auth(user),
    )
    # 400, not 401: the site treats a 401 as a logout
    assert response.status_code == 400


def test_a_test_account_cant_change_its_password(client, make_user):
    user = make_user(is_test=True)
    response = client.post(
        "/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=auth(user),
    )
    assert response.status_code == 403


def test_a_reset_code_sets_a_new_password(client, make_user):
    user = make_user()
    assert client.post("/auth/forgot-password", json={"identifier": user.email}).status_code == 204
    code = last_code()

    response = client.post(
        "/auth/reset-password", json={"identifier": user.email, "code": code, "new_password": NEW_PASSWORD}
    )
    assert response.status_code == 200
    assert login(client, user.username, NEW_PASSWORD).status_code == 200
    # a code works once
    response = client.post(
        "/auth/reset-password", json={"identifier": user.email, "code": code, "new_password": PASSWORD}
    )
    assert response.status_code == 400


def test_forgot_password_answers_the_same_for_unknown_accounts(client):
    assert client.post("/auth/forgot-password", json={"identifier": "nobody@example.com"}).status_code == 204
    assert outbox == []


def test_test_accounts_get_no_reset_email(client, make_user):
    user = make_user(is_test=True)
    client.post("/auth/forgot-password", json={"identifier": user.username})
    assert outbox == []
