"""Shared test setup.

Everything here runs before the app is imported, because importing backend.main runs the migrations and creates
the admin account. The tests get their own data folder, a fake mail server and stand-ins for the AI libraries,
so they never touch the real ilna.db, uploads/ or chroma_db/, never send an email, and run without the models.
"""

import importlib.abc
import importlib.machinery
import os
import shutil
import sys
import tempfile
import types
from unittest.mock import MagicMock

import pytest

# --- settings, before anything from backend/ is imported ---

DATA_DIR = tempfile.mkdtemp(prefix="ilna-tests-")
ADMIN_EMAIL = "admin@example.com"
os.environ.update(
    ILNA_DATA_DIR=DATA_DIR,
    SECRET_KEY="test-secret-key-that-is-long-enough-for-hs256",
    ADMIN_EMAIL=ADMIN_EMAIL,
    # set (if empty) so load_dotenv doesn't fill them in from the developer's .env
    SMTP_HOST="smtp.invalid",
    SMTP_PORT="587",
    SMTP_USER="tests",
    SMTP_PASSWORD="tests",
    SMTP_FROM="Ilna <no-reply@example.com>",
    GOOGLE_API_KEY="",
    API_DOCS="",
)

# --- stand-ins for the AI libraries: tests never load a model ---

AI_LIBRARIES = (
    "chromadb",
    "ctranslate2",
    "faster_whisper",
    "langchain_chroma",
    "langchain_community",
    "langchain_core",
    "langchain_google_genai",
    "langchain_huggingface",
    "langchain_text_splitters",
    "torch",
)


class StubClass(Exception):
    """Any class imported from a stubbed library. An Exception, so `except ModelAPIError` works too."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args)
        self.__dict__.update(kwargs)


class _StubModule(types.ModuleType):
    """A stubbed library: capitalized names are classes, everything else a MagicMock."""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        value = type(name, (StubClass,), {}) if name[:1].isupper() else MagicMock(name=f"{self.__name__}.{name}")
        setattr(self, name, value)
        return value


class _StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Answers imports of AI_LIBRARIES (and their submodules) with stub modules."""

    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in AI_LIBRARIES:
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        module = _StubModule(spec.name)
        module.__path__ = []
        return module

    def exec_module(self, module):
        pass


sys.meta_path.insert(0, _StubFinder())

# the stand-ins report no GPU, like the server
import ctranslate2
import torch

ctranslate2.get_cuda_device_count = lambda: 0
torch.cuda.is_available = lambda: False

# --- the app ---

from fastapi.testclient import TestClient

from backend import config

assert os.path.samefile(config.DATA_DIR, DATA_DIR), "tests must use their own data folder"

from backend.accounts.models import User
from backend.admin.account import get_admin_account
from backend.core import email as email_module
from backend.core import jobs, rate_limit
from backend.courses import routes as course_routes
from backend.database import Base, SessionLocal, engine
from backend.main import app
from backend.maintenance import service as maintenance
from backend.study import generator as study_generator
from tests.helpers import CATALOG_PICK, PASSWORD_HASH, STUDENT_DOMAIN, outbox, queued_jobs


def _record_job(fn, *args, **kwargs):
    queued_jobs.append((getattr(fn, "__name__", str(fn)), args))


email_module._send = outbox.append
jobs.submit = _record_job
study_generator.submit = _record_job
course_routes.schedule_note_index = lambda note_id, *args, **kwargs: queued_jobs.append(("index_note", (note_id,)))


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    shutil.rmtree(DATA_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
def clean_state():
    """Every test starts from an empty database and empty in-memory state."""
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    for folder in (config.UPLOAD_DIR, config.POST_IMAGE_DIR):
        for name in os.listdir(folder):
            os.remove(os.path.join(folder, name))
    rate_limit._tries.clear()
    maintenance.forget_cached()
    outbox.clear()
    queued_jobs.clear()
    with SessionLocal() as db:
        get_admin_account(db)
    yield


@pytest.fixture
def client():
    # https, so the Secure login cookie is kept between requests
    return TestClient(app, base_url="https://testserver")


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def make_user(db):
    """Makes a verified student who can log in with PASSWORD; keyword arguments override any field."""
    count = 0

    def make(**fields) -> User:
        nonlocal count
        count += 1
        values = {
            "username": f"student{count}",
            "first_name": "Test",
            "last_name": f"Student{count}",
            "email": f"student{count}@{STUDENT_DOMAIN}",
            "hashed_password": PASSWORD_HASH,
            "is_verified": True,
            **CATALOG_PICK,
        }
        values.update(fields)
        user = User(**values)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    return make
