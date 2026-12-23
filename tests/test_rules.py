"""Small rules tested on their own: votes, codes, passwords, emails, the job order and the rate limiter."""

import pytest
from fastapi import HTTPException

from backend.blog.votes import check_vote_dir, toggle_vote
from backend.core import rate_limit
from backend.core.catalog import is_student_email
from backend.core.jobs import Job, pick, score
from backend.core.security import (
    PASSWORD_RULES,
    check_password_strength,
    decrypt_secret,
    encrypt_secret,
    generate_password,
    is_maintenance_bypass,
)
from backend.courses.sharing import normalize_code
from backend.courses.transcription import _audio_length


class _FakeSession:
    """Records what toggle_vote adds and deletes."""

    def __init__(self):
        self.added, self.deleted = [], []

    def add(self, row):
        self.added.append(row)

    def delete(self, row):
        self.deleted.append(row)


class _Vote:
    def __init__(self, vote_dir):
        self.vote_dir = vote_dir


# --- votes ---


def test_toggle_vote_adds_a_new_vote():
    db = _FakeSession()
    assert toggle_vote(db, None, 1, lambda: _Vote(1)) == ("Vote added.", 1)
    assert len(db.added) == 1


def test_toggle_vote_removes_the_same_vote_again():
    db, existing = _FakeSession(), _Vote(1)
    assert toggle_vote(db, existing, 1, lambda: _Vote(1)) == ("Vote removed.", 0)
    assert db.deleted == [existing]


def test_toggle_vote_flips_the_other_way():
    db, existing = _FakeSession(), _Vote(1)
    assert toggle_vote(db, existing, -1, lambda: _Vote(-1)) == ("Vote updated.", -1)
    assert existing.vote_dir == -1


@pytest.mark.parametrize("vote_dir, ok", [(1, True), (-1, True), (0, False), (2, False)])
def test_check_vote_dir(vote_dir, ok):
    assert (check_vote_dir(vote_dir) is None) is ok


# --- course codes ---


@pytest.mark.parametrize("typed", ["k7q2m9xd", "K7Q2 M9XD", "k7q2-m9xd", " K7Q2-M9XD "])
def test_normalize_code_reads_what_people_type(typed):
    assert normalize_code(typed) == "K7Q2-M9XD"


# --- passwords ---


def test_a_weak_password_lists_what_it_misses():
    with pytest.raises(ValueError, match="an uppercase letter"):
        check_password_strength("password1!")


def test_generated_passwords_meet_every_rule():
    for _ in range(50):
        password = generate_password()
        assert all(rule(password) for rule, _ in PASSWORD_RULES)


def test_a_test_password_can_be_read_back():
    assert decrypt_secret(encrypt_secret("S3cret!")) == "S3cret!"
    assert decrypt_secret("not-encrypted") is None


# --- student emails ---


@pytest.mark.parametrize(
    "email, ok",
    [
        ("20201234@uni.edu", True),
        ("20201234@students.uni.edu", True),
        ("someone@UNI.EDU", True),
        ("someone@gmail.com", False),
        ("someone@notuni.edu", False),
    ],
)
def test_is_student_email(email, ok):
    assert is_student_email(email, {"domain": "uni.edu"}) is ok


# --- the AI job order ---


# a job for the order tests
def job(estimate, queued_at=0.0, user=1, order=0):
    return Job(fn=print, args=(), user_id=user, estimate_sec=estimate, queued_at=queued_at, order=order)


def test_small_jobs_go_first():
    assert pick([job(100, order=0), job(10, order=1)], now=0.0, recent_work={}).estimate_sec == 10


def test_a_long_job_moves_up_as_it_waits():
    old_big, new_small = job(100, queued_at=0.0, order=0), job(10, queued_at=200.0, order=1)
    assert pick([old_big, new_small], now=200.0, recent_work={}) is old_big


def test_users_who_had_a_turn_wait_behind_others():
    busy, fresh = job(10, user=1, order=0), job(10, user=2, order=1)
    assert pick([busy, fresh], now=0.0, recent_work={1: 500.0}) is fresh
    assert score(busy, 0.0, {1: 500.0}) == 510.0


def test_equal_scores_keep_first_come_first_served():
    first, second = job(10, order=0), job(10, order=1)
    assert pick([second, first], now=0.0, recent_work={}) is first


# --- the rate limiter ---


def test_hit_refuses_once_the_limit_is_reached():
    for _ in range(3):
        rate_limit.hit("test-key", 3, 60)
    with pytest.raises(HTTPException) as refused:
        rate_limit.hit("test-key", 3, 60)
    assert refused.value.status_code == 429
    assert int(refused.value.headers["Retry-After"]) >= 1


def test_check_doesnt_count_and_clear_forgets():
    rate_limit.record("test-key", 60)
    rate_limit.check("test-key", 2, 60)
    rate_limit.check("test-key", 2, 60)
    rate_limit.record("test-key", 60)
    with pytest.raises(HTTPException):
        rate_limit.check("test-key", 2, 60)
    rate_limit.clear("test-key")
    rate_limit.check("test-key", 2, 60)


# --- reading untrusted input ---


def test_a_broken_token_is_not_a_maintenance_bypass():
    assert is_maintenance_bypass("not-a-token") is False


def test_an_unreadable_recording_has_no_length(tmp_path):
    not_audio = tmp_path / "lecture.mp3"
    not_audio.write_bytes(b"this is not audio")
    assert _audio_length(str(not_audio)) is None
    assert _audio_length(str(tmp_path / "missing.mp3")) is None
