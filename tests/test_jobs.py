"""The background jobs, run directly with a fake model in place of Whisper."""

import json
from types import SimpleNamespace

import pytest

from backend.courses import transcription
from backend.courses.models import CourseMaterial, MaterialTranscript
from tests.helpers import auth, queued_jobs


class _FakeWhisper:
    """Answers transcribe() with fixed segments, or fails."""

    def __init__(self, segments=(), error=None):
        self.segments, self.error = segments, error

    def transcribe(self, file_path, **options):
        if self.error:
            raise self.error
        segments = (SimpleNamespace(start=start, end=end, text=text) for start, end, text in self.segments)
        return segments, SimpleNamespace(duration=12.345, language="en")


@pytest.fixture
def recording(client, make_user, db):
    """An uploaded recording waiting to be transcribed."""
    user = make_user()
    course = client.post("/courses/", json={"title": "Physics"}, headers=auth(user)).json()
    response = client.post(f"/courses/{course['id']}/upload", files={"file": ("a.mp3", b"ID3")}, headers=auth(user))
    queued_jobs.clear()
    return response.json()["id"]


def test_a_transcribed_recording_saves_its_segments_and_is_queued_for_indexing(recording, db, monkeypatch):
    whisper = _FakeWhisper([(0.0, 4.0, " Hello "), (4.0, 8.0, "  "), (8.0, 12.3, "world")])
    monkeypatch.setattr(transcription, "_get_model", lambda: whisper)

    transcription.transcribe_material(recording)

    transcript = db.query(MaterialTranscript).filter_by(material_id=recording).one()
    assert transcript.status == "done" and transcript.progress == 1 and transcript.language == "en"
    assert json.loads(transcript.segments) == [
        {"start": 0.0, "end": 4.0, "text": "Hello"},
        {"start": 8.0, "end": 12.3, "text": "world"},
    ]
    # an uploaded file arrives without a length, so the transcript's is kept
    assert db.get(CourseMaterial, recording).duration_sec == 12.35
    assert queued_jobs == [("index_transcript", (recording,))]


def test_a_failed_transcription_is_saved_with_its_reason(recording, db, monkeypatch):
    monkeypatch.setattr(transcription, "_get_model", lambda: _FakeWhisper(error=RuntimeError("bad audio")))

    transcription.transcribe_material(recording)

    transcript = db.query(MaterialTranscript).filter_by(material_id=recording).one()
    assert (transcript.status, transcript.error) == ("failed", "bad audio")
    assert queued_jobs == []


def test_a_recording_deleted_before_its_turn_is_skipped(recording, client, db, monkeypatch):
    monkeypatch.setattr(transcription, "_get_model", lambda: pytest.fail("Whisper shouldn't run"))
    db.query(MaterialTranscript).delete()
    db.query(CourseMaterial).delete()
    db.commit()

    transcription.transcribe_material(recording)
    assert queued_jobs == []
