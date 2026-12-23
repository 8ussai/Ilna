"""Usage limits, premium, the admin login and admin actions, account deletion and maintenance mode."""

import json
import os
from datetime import timedelta

import pytest

from backend import config
from backend.accounts.models import User
from backend.blog.models import Post
from backend.config import ADMIN_EMAIL
from backend.courses.models import Course, CourseMaterial
from backend.database import utc_now
from backend.notifications.models import Notification
from tests.helpers import admin_auth, auth, last_code, outbox


@pytest.fixture
def student(make_user):
    return make_user()


# --- summaries and quizzes: the daily limits ---


@pytest.fixture
def course_with_note(client, student, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    course = client.post("/courses/", json={"title": "Biology"}, headers=auth(student)).json()
    note = client.post(
        f"/courses/{course['id']}/notes", json={"title": "Cells", "content": "Cells have parts."}, headers=auth(student)
    ).json()
    return course["id"], note["id"]


# asks for a summary of the note
def ask_for_summary(client, user, course_id, note_id):
    return client.post(
        f"/courses/{course_id}/study",
        json={"kind": "summary", "sources": [{"type": "note", "id": note_id}]},
        headers=auth(user),
    )


def test_summaries_are_limited_per_day(client, student, course_with_note):
    course_id, note_id = course_with_note
    for _ in range(config.STUDY_DAILY_LIMITS["summary"]):
        assert ask_for_summary(client, student, course_id, note_id).status_code == 202
    assert ask_for_summary(client, student, course_id, note_id).status_code == 429


def test_premium_has_a_hidden_cap_shown_as_its_limit(client, make_user, db):
    premium = make_user(is_premium=True)
    usage = client.get("/me/usage", headers=auth(premium)).json()
    assert usage["premium"] is True
    assert usage["summary"]["limit"] == config.PREMIUM_STUDY_DAILY_LIMITS["summary"]
    assert usage["course_limit"] is None
    assert usage["storage"]["limit_bytes"] == config.PREMIUM_STORAGE_LIMIT_BYTES


def test_a_normal_student_sees_the_normal_limits(client, student):
    usage = client.get("/me/usage", headers=auth(student)).json()
    assert usage["premium"] is False
    assert usage["course_limit"] == config.COURSE_LIMIT
    assert usage["storage"] == {"used_bytes": 0, "limit_bytes": config.STORAGE_LIMIT_BYTES}


def test_only_premium_can_pick_a_custom_theme_color(client, student, make_user):
    assert client.put("/me/accent-color", json={"accent_color": "#123456"}, headers=auth(student)).status_code == 403
    assert client.put("/me/accent-color", json={"accent_color": "teal"}, headers=auth(student)).status_code == 200
    premium = make_user(is_premium=True)
    response = client.put("/me/accent-color", json={"accent_color": "#123456"}, headers=auth(premium))
    assert response.json()["accent_color"] == "#123456"


# --- the admin login ---


def test_the_admin_logs_in_with_an_emailed_code(client):
    assert client.post("/admin/request-code", json={"email": ADMIN_EMAIL}).status_code == 202
    assert outbox[-1]["To"] == ADMIN_EMAIL
    response = client.post("/admin/verify-code", json={"email": ADMIN_EMAIL, "code": last_code()})
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert client.get("/admin/session", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_another_email_gets_no_admin_code(client):
    assert client.post("/admin/request-code", json={"email": "someone@example.com"}).status_code == 202
    assert outbox == []


def test_admin_routes_refuse_students(client, student):
    assert client.get("/admin/users").status_code == 401
    assert client.get("/admin/users", headers=auth(student)).status_code == 401
    assert client.get("/admin/users", headers=admin_auth()).status_code == 200


# --- admin actions on students ---


def test_a_ban_logs_the_student_out_at_once(client, student):
    assert client.get("/auth/me", headers=auth(student)).status_code == 200
    response = client.post(f"/admin/users/{student.id}/ban", json={"reason": "Spam"}, headers=admin_auth())
    assert response.status_code == 200
    assert client.get("/auth/me", headers=auth(student)).json()["detail"] == "Account suspended"
    assert outbox[-1]["Subject"] == "Your ILNA account has been suspended"

    client.post(f"/admin/users/{student.id}/unban", headers=admin_auth())
    assert client.get("/auth/me", headers=auth(student)).status_code == 200


def test_granting_premium_notifies_the_student(client, student, db):
    response = client.post(f"/admin/users/{student.id}/premium", headers=admin_auth())
    assert response.status_code == 200
    db.expire_all()
    assert db.get(User, student.id).is_premium
    assert db.query(Notification).filter_by(user_id=student.id, type="premium_granted").count() == 1


def test_deleting_a_student_removes_their_things(client, student, make_user, db):
    other = make_user()
    course = client.post("/courses/", json={"title": "Mine"}, headers=auth(student)).json()
    client.post(f"/courses/{course['id']}/upload", files={"file": ("a.pdf", b"%PDF")}, headers=auth(student))
    path = db.query(CourseMaterial).one().file_path
    client.post("/posts/", data={"content": "Hi", "scope": "general"}, headers=auth(student))
    other_post = client.post("/posts/", data={"content": "Yo", "scope": "general"}, headers=auth(other)).json()
    client.post(f"/posts/{other_post['id']}/vote", json={"vote_dir": 1}, headers=auth(student))

    student_id = student.id
    # the username has to be typed to confirm
    url = f"/admin/users/{student_id}/delete"
    assert client.post(url, json={"confirm_username": "wrong"}, headers=admin_auth()).status_code == 400
    assert client.post(url, json={"confirm_username": student.username}, headers=admin_auth()).status_code == 204

    db.expire_all()
    assert db.get(User, student_id) is None
    assert db.query(Course).count() == 0
    assert not os.path.exists(path)
    assert [p.user_id for p in db.query(Post)] == [other.id]
    assert client.get(f"/posts/{other_post['id']}", headers=auth(other)).json()["votes_count"] == 0


# --- maintenance mode ---


# closes the site from now for an hour
def close_site(client):
    ends_at = (utc_now() + timedelta(hours=1)).isoformat()
    response = client.put("/admin/maintenance", json={"message": "Back soon", "ends_at": ends_at}, headers=admin_auth())
    assert response.json()["state"] == "on"


def test_a_closed_site_answers_students_with_503(client, student):
    close_site(client)
    response = client.get("/auth/me", headers=auth(student))
    assert response.status_code == 503
    assert response.json()["detail"]["message"] == "Back soon"
    assert "retry-after" in response.headers
    # the admin panel and the status check still answer
    assert client.get("/meta/status").status_code == 200
    assert client.get("/admin/users", headers=admin_auth()).status_code == 200


def test_a_test_user_opened_from_the_admin_panel_gets_past_maintenance(client, make_user):
    tester = make_user(is_test=True)
    close_site(client)
    response = client.post(f"/admin/maintenance/enter/{tester.id}", headers=admin_auth())
    assert response.status_code == 200
    # the bypass login is set as the browser's cookie
    assert client.get("/auth/me").json()["id"] == tester.id


def test_ending_maintenance_opens_the_site(client, student):
    close_site(client)
    assert client.delete("/admin/maintenance", headers=admin_auth()).json()["state"] == "off"
    assert client.get("/auth/me", headers=auth(student)).status_code == 200


# --- headers ---


def test_every_answer_has_the_security_headers(client):
    response = client.get("/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["content-security-policy"].startswith("default-src 'none'")
    assert "max-age" in response.headers["strict-transport-security"]


def test_the_api_docs_are_off_by_default(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


# --- removing posts and replies ---


def test_removing_a_post_tells_its_author_why(client, student, db):
    post_id = client.post("/posts/", data={"content": "Rude", "scope": "general"}, headers=auth(student)).json()["id"]
    response = client.post(f"/admin/posts/{post_id}/remove", json={"reason": "Be kind"}, headers=admin_auth())
    assert response.status_code == 204

    notice = db.query(Notification).filter_by(user_id=student.id, type="post_removed").one()
    assert json.loads(notice.message) == {"ref": f"P{post_id}", "reason": "Be kind", "preview": "Rude", "post_id": None}
    assert client.get(f"/posts/{post_id}", headers=auth(student)).status_code == 404


def test_removing_a_reply_tells_its_author_and_names_the_post(client, student, make_user, db):
    other = make_user()
    post_id = client.post("/posts/", data={"content": "Hi", "scope": "general"}, headers=auth(other)).json()["id"]
    reply = client.post(f"/posts/{post_id}/replies", json={"content": "Spam"}, headers=auth(student)).json()
    response = client.post(f"/admin/replies/{reply['id']}/remove", json={"reason": "Spam"}, headers=admin_auth())
    assert response.status_code == 204

    notice = db.query(Notification).filter_by(user_id=student.id, type="reply_removed").one()
    assert json.loads(notice.message)["ref"] == f"R{reply['id']}"
    assert json.loads(notice.message)["post_id"] == post_id


# --- the notifications list ---


def test_notifications_show_what_happened(client, student, make_user):
    other = make_user()
    post_id = client.post("/posts/", data={"content": "My post", "scope": "general"}, headers=auth(student)).json()[
        "id"
    ]
    client.post(f"/posts/{post_id}/vote", json={"vote_dir": 1}, headers=auth(other))
    client.post(f"/posts/{post_id}/replies", json={"content": "Nice one"}, headers=auth(other))
    client.post(f"/admin/posts/{post_id}/remove", json={"reason": "Off topic"}, headers=admin_auth())
    client.post(
        "/admin/messages", json={"target": "everyone", "message": "Hello all", "confirm_count": 2}, headers=admin_auth()
    )

    notices = client.get("/me/notifications", headers=auth(student)).json()
    by_type = {n["type"]: n for n in notices}
    assert by_type["post_removed"]["preview"] == "My post"
    assert (by_type["post_removed"]["reason"], by_type["post_removed"]["ref"]) == ("Off topic", f"P{post_id}")
    assert by_type["post_removed"]["actor_is_admin"] is True
    assert by_type["admin_message"]["preview"] == "Hello all"
    assert client.get("/me/notifications/unread-count", headers=auth(student)).json()["count"] == 2


def test_an_admin_message_needs_the_count_that_was_shown(client, student):
    message = {"target": "everyone", "message": "Hi", "confirm_count": 5}
    response = client.post("/admin/messages", json=message, headers=admin_auth())
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "count_changed", "count": 1}


def test_activity_lists_posts_and_replies_newest_first(client, student):
    post_id = client.post("/posts/", data={"content": "First", "scope": "general"}, headers=auth(student)).json()["id"]
    client.post(f"/posts/{post_id}/replies", json={"content": "Second"}, headers=auth(student))
    activity = client.get("/me/activity", headers=auth(student)).json()
    assert {(a["type"], a["content"]) for a in activity} == {("post", "First"), ("reply", "Second")}


def test_a_summary_needs_sources_that_are_ready(client, student, course_with_note):
    course_id, note_id = course_with_note
    url = f"/courses/{course_id}/study"

    def ask(source):
        return client.post(url, json={"kind": "summary", "sources": [source]}, headers=auth(student))

    drawing = client.post(
        f"/courses/{course_id}/notes",
        json={"kind": "drawing", "content": '{"pages": [{"strokes": []}]}'},
        headers=auth(student),
    ).json()
    empty = client.post(f"/courses/{course_id}/notes", json={"content": "  "}, headers=auth(student)).json()
    upload = client.post(f"/courses/{course_id}/upload", files={"file": ("a.pdf", b"%PDF")}, headers=auth(student))

    assert ask({"type": "note", "id": drawing["id"]}).json()["detail"] == "Drawn notes can't be read yet."
    assert ask({"type": "note", "id": empty["id"]}).json()["detail"] == "A chosen note is empty."
    assert ask({"type": "note", "id": 999}).json()["detail"] == "A chosen note isn't in this course."
    assert ask({"type": "material", "id": 999}).json()["detail"] == "A chosen file or recording isn't in this course."
    assert "still being prepared" in ask({"type": "material", "id": upload.json()["id"]}).json()["detail"]
