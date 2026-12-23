"""The background jobs, run directly with a fake model in place of Whisper."""

import json
from types import SimpleNamespace

import pytest

from backend.courses import transcription
from backend.courses.models import CourseMaterial, MaterialTranscript
from backend.main import _requeue_unfinished_work
from backend.study import generator
from backend.study.models import StudyItem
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


# --- writing summaries ---


class _FakeSummary:
    def model_dump(self):
        return {"title": "Cells", "sections": []}


@pytest.fixture
def summary_item(client, make_user, monkeypatch):
    """A summary of a typed note, waiting to be written."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    user = make_user()
    course = client.post("/courses/", json={"title": "Biology"}, headers=auth(user)).json()
    note = client.post(
        f"/courses/{course['id']}/notes", json={"title": "Cells", "content": "Cells have parts."}, headers=auth(user)
    ).json()
    response = client.post(
        f"/courses/{course['id']}/study",
        json={"kind": "summary", "sources": [{"type": "note", "id": note["id"]}]},
        headers=auth(user),
    )
    # the translation runs after the main version; here it's only recorded
    translated = []
    monkeypatch.setattr(generator, "translate_item", translated.append)
    return response.json()["id"], translated


def test_a_written_summary_is_saved_then_translated(summary_item, db, monkeypatch):
    item_id, translated = summary_item
    asked = []
    monkeypatch.setattr(generator, "_write_summary", lambda *args: asked.append(args) or _FakeSummary())

    generator.generate_item(item_id)

    item = db.get(StudyItem, item_id)
    assert (item.status, item.main_language, item.translation_status) == ("done", "en", "pending")
    assert json.loads(item.content) == {"en": {"title": "Cells", "sections": []}}
    parts, length, language = asked[0]
    assert "Cells have parts." in parts[0] and (length, language) == ("brief", "en")
    assert translated == [item_id]


def test_a_failed_summary_is_saved_with_its_reason(summary_item, db, monkeypatch):
    item_id, translated = summary_item

    def out_of_quota(*args):
        raise generator.StudyError("quota")

    monkeypatch.setattr(generator, "_write_summary", out_of_quota)

    generator.generate_item(item_id)

    item = db.get(StudyItem, item_id)
    assert item.status == "failed" and item.error == generator.ERRORS["quota"]
    assert translated == []


# --- after a restart ---


def test_a_restart_queues_the_unfinished_work_again(client, make_user):
    user = make_user()
    course = client.post("/courses/", json={"title": "Chemistry"}, headers=auth(user)).json()
    url = f"/courses/{course['id']}/upload"
    recording = client.post(url, files={"file": ("a.mp3", b"ID3")}, headers=auth(user)).json()["id"]
    document = client.post(url, files={"file": ("b.pdf", b"%PDF")}, headers=auth(user)).json()["id"]
    queued_jobs.clear()

    _requeue_unfinished_work()

    assert ("transcribe_material", (recording,)) in queued_jobs
    assert any(name == "index_course_material" and args[1] == document for name, args in queued_jobs)
