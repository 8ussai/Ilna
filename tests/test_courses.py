"""Courses: who can open and change them, the course limit, uploads and their limits, and sharing."""

import os

import pytest

from backend.accounts import usage
from backend.config import COURSE_LIMIT
from backend.courses import routes as course_routes
from backend.courses.models import CourseMaterial
from tests.helpers import auth, queued_jobs

PDF = b"%PDF-1.4 a tiny test file"


@pytest.fixture
def owner(make_user):
    return make_user()


@pytest.fixture
def course(client, owner):
    response = client.post("/courses/", json={"title": "Algorithms"}, headers=auth(owner))
    assert response.status_code == 201
    return response.json()


# uploads a file to a course
def upload(client, user, course_id, name="slides.pdf", content=PDF, **form):
    return client.post(f"/courses/{course_id}/upload", files={"file": (name, content)}, data=form, headers=auth(user))


# --- making courses ---


def test_a_new_course_gets_a_share_code(course):
    assert course["title"] == "Algorithms"
    assert len(course["share_code"]) == 9 and course["share_code"][4] == "-"


def test_a_course_needs_a_title(client, owner):
    assert client.post("/courses/", json={"title": "   "}, headers=auth(owner)).status_code == 422


def test_a_student_can_have_up_to_the_course_limit(client, owner):
    for n in range(COURSE_LIMIT):
        assert client.post("/courses/", json={"title": f"Course {n}"}, headers=auth(owner)).status_code == 201
    assert client.post("/courses/", json={"title": "One more"}, headers=auth(owner)).status_code == 403


def test_premium_has_no_course_limit(client, make_user):
    premium = make_user(is_premium=True)
    for n in range(COURSE_LIMIT + 1):
        assert client.post("/courses/", json={"title": f"Course {n}"}, headers=auth(premium)).status_code == 201


# --- who can open and change a course ---


def test_a_private_course_is_hidden_from_others(client, course, make_user):
    stranger = make_user()
    # 404, the same as a course that doesn't exist
    assert client.get(f"/courses/{course['id']}", headers=auth(stranger)).status_code == 404
    assert client.get(f"/courses/by-code/{course['share_code']}", headers=auth(stranger)).status_code == 404


def test_a_public_course_can_be_added_and_read_but_not_changed(client, owner, course, make_user):
    client.put(
        f"/courses/{course['id']}/sharing",
        json={"is_public": True, "notes_downloadable": False},
        headers=auth(owner),
    )
    member = make_user()
    assert client.get(f"/courses/by-code/{course['share_code'].lower()}", headers=auth(member)).status_code == 200
    assert client.post(f"/courses/{course['id']}/membership", headers=auth(member)).status_code == 200

    assert client.get(f"/courses/{course['id']}", headers=auth(member)).json()["is_owner"] is False
    response = client.patch(f"/courses/{course['id']}", json={"title": "Mine now"}, headers=auth(member))
    assert response.status_code == 403
    assert upload(client, member, course["id"]).status_code == 403


def test_a_member_loses_the_course_when_it_goes_private(client, owner, course, make_user):
    public = {"is_public": True, "notes_downloadable": False}
    client.put(f"/courses/{course['id']}/sharing", json=public, headers=auth(owner))
    member = make_user()
    client.post(f"/courses/{course['id']}/membership", headers=auth(member))

    client.put(f"/courses/{course['id']}/sharing", json={**public, "is_public": False}, headers=auth(owner))
    assert client.get(f"/courses/{course['id']}", headers=auth(member)).status_code == 404


def test_a_course_shared_with_one_person_reaches_only_them(client, owner, course, make_user):
    friend, other = make_user(), make_user()
    client.put(
        f"/courses/{course['id']}/sharing",
        json={"is_public": False, "notes_downloadable": False, "user_ids": [friend.id]},
        headers=auth(owner),
    )
    assert [c["id"] for c in client.get("/courses/shared-with-me", headers=auth(friend)).json()] == [course["id"]]
    assert client.get("/courses/shared-with-me", headers=auth(other)).json() == []


def test_an_added_course_counts_toward_the_limit(client, owner, course, make_user):
    client.put(
        f"/courses/{course['id']}/sharing",
        json={"is_public": True, "notes_downloadable": False},
        headers=auth(owner),
    )
    member = make_user()
    for n in range(COURSE_LIMIT):
        client.post("/courses/", json={"title": f"Course {n}"}, headers=auth(member))
    assert client.post(f"/courses/{course['id']}/membership", headers=auth(member)).status_code == 403


def test_deleting_a_course_removes_its_files(client, owner, course, db):
    upload(client, owner, course["id"])
    path = db.query(CourseMaterial).one().file_path
    assert os.path.isfile(path)

    assert client.delete(f"/courses/{course['id']}", headers=auth(owner)).status_code == 204
    assert not os.path.exists(path)
    assert db.query(CourseMaterial).count() == 0


# --- uploads ---


def test_a_document_upload_is_saved_and_queued_for_indexing(client, owner, course):
    response = upload(client, owner, course["id"])
    assert response.status_code == 201
    material = response.json()
    assert material["kind"] == "document" and material["size_bytes"] == len(PDF)
    job_name, (_, material_id, course_id) = queued_jobs[-1]
    assert (job_name, material_id, course_id) == ("index_course_material", material["id"], course["id"])

    file = client.get(f"/courses/{course['id']}/materials/{material['id']}/file", headers=auth(owner))
    assert file.content == PDF


def test_a_recording_upload_is_queued_for_transcription(client, owner, course):
    response = upload(client, owner, course["id"], "lecture.mp3", b"ID3 audio", duration_sec="60", language="ar")
    assert response.status_code == 201
    assert response.json()["transcript"]["status"] == "pending"
    assert queued_jobs[-1][0] == "transcribe_material"


def test_uploads_only_take_allowed_file_types(client, owner, course):
    assert upload(client, owner, course["id"], "virus.exe").status_code == 400
    assert upload(client, owner, course["id"], "no_extension").status_code == 400


def test_duration_and_language_are_only_for_recordings(client, owner, course):
    assert upload(client, owner, course["id"], duration_sec="60").status_code == 400
    assert upload(client, owner, course["id"], "a.mp3", b"ID3", duration_sec="-1").status_code == 400
    assert upload(client, owner, course["id"], "a.mp3", b"ID3", language="fr").status_code == 400


def test_a_file_over_the_size_limit_is_refused(client, owner, course, monkeypatch):
    monkeypatch.setattr(course_routes, "MAX_UPLOAD_BYTES", 10)
    response = upload(client, owner, course["id"], content=b"x" * 11)
    assert response.status_code == 413
    assert "MB" in response.json()["detail"]
    assert os.listdir(course_routes.UPLOAD_DIR) == []


def test_a_file_over_the_storage_limit_is_refused(client, owner, course, monkeypatch):
    monkeypatch.setattr(usage, "STORAGE_LIMIT_BYTES", len(PDF) + 5)
    assert upload(client, owner, course["id"]).status_code == 201
    response = upload(client, owner, course["id"])
    assert response.status_code == 413
    assert response.json()["detail"] == "This file would go over your storage limit."


def test_premium_gets_more_storage(client, make_user, monkeypatch):
    monkeypatch.setattr(usage, "STORAGE_LIMIT_BYTES", len(PDF) + 5)
    premium = make_user(is_premium=True)
    course = client.post("/courses/", json={"title": "Big"}, headers=auth(premium)).json()
    assert upload(client, premium, course["id"]).status_code == 201
    assert upload(client, premium, course["id"]).status_code == 201


@pytest.mark.xfail(strict=True, reason="the upload route still sends str(e); fixed in the Clean Code refactor")
def test_a_failed_save_doesnt_tell_the_browser_why(client, owner, course, monkeypatch):
    # a disk error while saving must not send the server's details to the browser
    def broken_open(*args, **kwargs):
        raise OSError("disk full at C:\\secret\\path")

    monkeypatch.setattr(course_routes, "open", broken_open, raising=False)
    response = upload(client, owner, course["id"])
    assert response.status_code == 500
    assert "secret" not in response.text
