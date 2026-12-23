"""The blogs: who sees a post, anonymous posts, replies, votes and their notifications, and reports."""

import io

import pytest
from PIL import Image

from backend.blog.models import Post
from backend.notifications.models import Notification
from tests.helpers import OTHER_UNIVERSITY_PICK, auth


# writes a post as the user
def post(client, user, content="Hello", scope="general", **form):
    return client.post("/posts/", data={"content": content, "scope": scope, **form}, headers=auth(user))


# votes on a post as the user
def vote(client, user, post_id, direction):
    return client.post(f"/posts/{post_id}/vote", json={"vote_dir": direction}, headers=auth(user))


@pytest.fixture
def author(make_user):
    return make_user()


@pytest.fixture
def reader(make_user):
    return make_user()


# --- posting and seeing posts ---


def test_a_post_shows_in_its_blog(client, author, reader):
    created = post(client, author, "First post")
    assert created.status_code == 201
    feed = client.get("/posts/", params={"scope": "general", "sort": "new"}, headers=auth(reader)).json()
    assert [p["content"] for p in feed] == ["First post"]


def test_an_empty_post_is_refused(client, author):
    assert post(client, author, "   ").status_code == 422


def test_a_university_post_is_only_for_that_university(client, author, reader, make_user):
    elsewhere = make_user(**OTHER_UNIVERSITY_PICK)
    post_id = post(client, author, scope="university").json()["id"]

    assert client.get(f"/posts/{post_id}", headers=auth(reader)).status_code == 200
    assert client.get(f"/posts/{post_id}", headers=auth(elsewhere)).status_code == 403
    feed = client.get("/posts/", params={"scope": "university"}, headers=auth(elsewhere)).json()
    assert feed == []
    assert vote(client, elsewhere, post_id, 1).status_code == 403


def test_an_anonymous_post_hides_its_author_even_from_them(client, author, reader):
    post_id = post(client, author, is_anonymous="true").json()["id"]
    for viewer in (author, reader):
        seen = client.get(f"/posts/{post_id}", headers=auth(viewer)).json()
        assert seen["user_id"] is None
        assert seen["author"]["username"] == "" and seen["university"] == ""
    assert client.get(f"/posts/{post_id}", headers=auth(author)).json()["is_mine"] is True
    assert client.get(f"/posts/{post_id}", headers=auth(reader)).json()["is_mine"] is False


def test_only_the_author_can_delete_a_post(client, author, reader):
    post_id = post(client, author).json()["id"]
    assert client.delete(f"/posts/{post_id}", headers=auth(reader)).status_code == 403
    assert client.delete(f"/posts/{post_id}", headers=auth(author)).status_code == 204
    assert client.get(f"/posts/{post_id}", headers=auth(author)).status_code == 404


def test_test_accounts_can_read_but_not_post_reply_or_vote(client, author, make_user):
    tester = make_user(is_test=True)
    post_id = post(client, author).json()["id"]
    assert client.get(f"/posts/{post_id}", headers=auth(tester)).status_code == 200
    assert post(client, tester).status_code == 403
    assert vote(client, tester, post_id, 1).status_code == 403
    reply = client.post(f"/posts/{post_id}/replies", json={"content": "Hi"}, headers=auth(tester))
    assert reply.status_code == 403


# --- votes ---


def test_voting_adds_flips_and_takes_back(client, author, reader):
    post_id = post(client, author).json()["id"]
    assert vote(client, reader, post_id, 1).json() == {"message": "Vote added.", "vote_dir": 1, "votes_count": 1}
    assert vote(client, reader, post_id, -1).json() == {"message": "Vote updated.", "vote_dir": -1, "votes_count": -1}
    assert vote(client, reader, post_id, -1).json() == {"message": "Vote removed.", "vote_dir": 0, "votes_count": 0}


def test_a_vote_must_be_up_or_down(client, author, reader):
    post_id = post(client, author).json()["id"]
    assert vote(client, reader, post_id, 2).status_code == 422


def test_a_vote_keeps_one_notification_that_follows_it(client, author, reader, db):
    post_id = post(client, author).json()["id"]

    def notices():
        db.expire_all()
        return db.query(Notification).filter_by(user_id=author.id, type="post_vote").all()

    vote(client, reader, post_id, 1)
    assert [n.vote_dir for n in notices()] == [1]
    vote(client, reader, post_id, -1)
    assert [n.vote_dir for n in notices()] == [-1]
    vote(client, reader, post_id, -1)
    assert notices() == []


def test_voting_on_your_own_post_notifies_nobody(client, author, db):
    post_id = post(client, author).json()["id"]
    vote(client, author, post_id, 1)
    assert db.query(Notification).count() == 0


def test_reply_votes_work_like_post_votes(client, author, reader):
    post_id = post(client, author).json()["id"]
    reply_id = client.post(f"/posts/{post_id}/replies", json={"content": "Hi"}, headers=auth(author)).json()["id"]
    response = client.post(f"/replies/{reply_id}/vote", json={"vote_dir": 1}, headers=auth(reader))
    assert response.json() == {"message": "Vote added.", "vote_dir": 1, "votes_count": 1}
    response = client.post(f"/replies/{reply_id}/vote", json={"vote_dir": 1}, headers=auth(reader))
    assert response.json()["votes_count"] == 0


# --- replies ---


def test_a_reply_notifies_the_post_author(client, author, reader, db):
    post_id = post(client, author).json()["id"]
    response = client.post(f"/posts/{post_id}/replies", json={"content": "Nice"}, headers=auth(reader))
    assert response.status_code == 201
    assert db.query(Notification).filter_by(user_id=author.id, type="post_reply").count() == 1


def test_a_reply_must_answer_a_reply_on_the_same_post(client, author):
    first = post(client, author).json()["id"]
    second = post(client, author).json()["id"]
    reply_id = client.post(f"/posts/{first}/replies", json={"content": "Hi"}, headers=auth(author)).json()["id"]
    response = client.post(
        f"/posts/{second}/replies", json={"content": "Hi", "parent_id": reply_id}, headers=auth(author)
    )
    assert response.status_code == 400


# --- reports ---


def test_a_post_can_be_reported_once(client, author, reader):
    post_id = post(client, author).json()["id"]
    report = {"reason": "spam"}
    assert client.post(f"/posts/{post_id}/report", json=report, headers=auth(reader)).status_code == 201
    assert client.post(f"/posts/{post_id}/report", json=report, headers=auth(reader)).status_code == 409


def test_you_cant_report_your_own_post(client, author):
    post_id = post(client, author).json()["id"]
    assert client.post(f"/posts/{post_id}/report", json={"reason": "spam"}, headers=auth(author)).status_code == 400


def test_an_anonymous_author_replying_in_their_thread_shows_as_author(client, author, reader):
    post_id = post(client, author, is_anonymous="true").json()["id"]
    client.post(f"/posts/{post_id}/replies", json={"content": "Me", "is_anonymous": True}, headers=auth(author))
    client.post(f"/posts/{post_id}/replies", json={"content": "Hi", "is_anonymous": True}, headers=auth(reader))

    seen = client.get(f"/posts/{post_id}/replies", headers=auth(reader)).json()
    authors = {r["content"]: r["author"] for r in seen}
    assert authors["Me"]["is_thread_author"] is True and authors["Me"]["username"] == ""
    assert authors["Hi"]["is_thread_author"] is False and authors["Hi"]["anon_number"] == 1


# --- pictures ---


# a small PNG picture
def png(width=40, height=30) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "red").save(buffer, format="PNG")
    return buffer.getvalue()


def test_a_post_can_have_pictures(client, author, reader):
    response = client.post(
        "/posts/",
        data={"content": "Look", "scope": "general"},
        files=[("images", ("a.png", png())), ("images", ("b.png", png(10, 10)))],
        headers=auth(author),
    )
    assert response.status_code == 201
    images = response.json()["images"]
    assert [(i["width"], i["height"]) for i in images] == [(40, 30), (10, 10)]

    picture = client.get(f"/posts/{response.json()['id']}/images/{images[0]['id']}", headers=auth(reader))
    assert picture.headers["content-type"] == "image/webp"


def test_a_post_refuses_a_file_that_isnt_a_picture(client, author, db):
    response = client.post(
        "/posts/",
        data={"content": "Look", "scope": "general"},
        files=[("images", ("a.png", b"not a picture"))],
        headers=auth(author),
    )
    assert response.status_code == 400
    assert db.query(Post).count() == 0


def test_a_post_takes_up_to_four_pictures(client, author):
    files = [("images", (f"{n}.png", png())) for n in range(5)]
    response = client.post("/posts/", data={"content": "Many", "scope": "general"}, files=files, headers=auth(author))
    assert response.status_code == 400
