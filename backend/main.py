import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from backend import config
from backend.accounts import auth_routes, me_routes

# every model module, so each table is registered with Base before the first query
from backend.admin import auth_routes as admin_auth_routes
from backend.admin import contact_routes as admin_contact_routes
from backend.admin import course_routes as admin_course_routes
from backend.admin import log_routes as admin_log_routes
from backend.admin import message_routes as admin_message_routes
from backend.admin import post_routes as admin_post_routes
from backend.admin import report_routes as admin_report_routes
from backend.admin import user_routes as admin_user_routes
from backend.admin.account import get_admin_account
from backend.blog import post_routes, reply_routes, report_routes
from backend.contact import routes as contact_routes
from backend.core.security import is_maintenance_bypass
from backend.core.security_headers import SecurityHeadersMiddleware
from backend.core.session_cookie import request_token
from backend.courses import routes as course_routes
from backend.courses import sharing_routes as course_sharing_routes
from backend.courses.models import CourseMaterial, MaterialTranscript
from backend.courses.note_index import queue_note_index, stale_note_ids
from backend.courses.rag_pipeline import queue_document_index
from backend.courses.transcription import queue_transcript_index, queue_transcription
from backend.database import SessionLocal, utc_now
from backend.friends import routes as friend_routes
from backend.maintenance import routes as maintenance_routes
from backend.maintenance import service as maintenance
from backend.meta import routes as meta_routes
from backend.migrations.runner import run_migrations
from backend.notifications import routes as notification_routes
from backend.study import generator as study_generator
from backend.study import routes as study_routes

# the app's own info messages (like sign-up code problems) go to the server log;
# libraries stay quiet below warnings
_log_handler = logging.StreamHandler()
_log_handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s - %(message)s"))
_app_logger = logging.getLogger("backend")
_app_logger.addHandler(_log_handler)
_app_logger.setLevel(logging.INFO)
_app_logger.propagate = False


def _requeue_unfinished_work():
    """Jobs live in memory, so work cut off by a restart is found again here and queued."""
    db = SessionLocal()
    try:
        transcripts, unindexed_transcripts, documents, notes = _unfinished_work(db)
        study_items = study_generator.requeue_unfinished(db)
    finally:
        db.close()

    for (material_id,) in transcripts:
        queue_transcription(material_id)
    for (material_id,) in unindexed_transcripts:
        queue_transcript_index(material_id)
    for (material_id,) in documents:
        queue_document_index(material_id)
    for note_id in notes:
        queue_note_index(note_id)
    if transcripts or unindexed_transcripts or documents or notes:
        print(
            f"[Jobs] Re-queued {len(transcripts) + len(unindexed_transcripts)} recordings, "
            f"{len(documents)} documents and {len(notes)} notes"
        )
    if study_items:
        print(f"[Study] Re-queued {study_items} summaries and quizzes")


def _unfinished_work(db):
    """Recordings to transcribe, transcripts and documents to index, and notes to index again."""
    transcripts = (
        db.query(MaterialTranscript.material_id)
        .filter(MaterialTranscript.status.in_(["pending", "processing"]))
        .order_by(MaterialTranscript.id)
        .all()
    )
    # transcribed, but cut off (or failed) before it was indexed for AI
    unindexed_transcripts = (
        db.query(MaterialTranscript.material_id)
        .join(CourseMaterial, CourseMaterial.id == MaterialTranscript.material_id)
        .filter(MaterialTranscript.status == "done", CourseMaterial.is_rag_indexed.is_(False))
        .order_by(MaterialTranscript.id)
        .all()
    )
    documents = (
        db.query(CourseMaterial.id)
        .filter(CourseMaterial.kind == "document", CourseMaterial.is_rag_indexed.is_(False))
        .order_by(CourseMaterial.id)
        .all()
    )
    return transcripts, unindexed_transcripts, documents, stale_note_ids(db)


# on startup, queues work a restart cut off
@asynccontextmanager
async def lifespan(_app: FastAPI):
    _requeue_unfinished_work()
    yield


app = FastAPI(
    title="ilna API",
    description="Academic Platform API for managing courses, users, and authentication.",
    version="2.2.6",
    lifespan=lifespan,
    docs_url="/docs" if config.API_DOCS else None,
    redoc_url="/redoc" if config.API_DOCS else None,
    openapi_url="/openapi.json" if config.API_DOCS else None,
)

# what still answers while the site is closed: the admin panel, the status check the app polls, the catalog, docs,
# and logging out, which only clears the caller's own login cookie
MAINTENANCE_OPEN_PATHS = ("/admin", "/meta", "/health", "/docs", "/redoc", "/openapi.json", "/auth/logout")


async def _maintenance_gate(request: Request, call_next):
    """While a maintenance window is on, every student request gets 503 with the message and end time,
    except a test user's login opened from the admin panel."""
    if request.method == "OPTIONS" or request.url.path.startswith(MAINTENANCE_OPEN_PATHS):
        return await call_next(request)
    window = maintenance.current_window()
    if window is None or maintenance.state(window) != "on":
        return await call_next(request)
    token = request_token(request)
    if token and is_maintenance_bypass(token):
        return await call_next(request)
    seconds_left = max(1, int((window.ends_at - utc_now()).total_seconds()))
    return JSONResponse(
        status_code=503,
        content={"detail": maintenance.closed_detail(window)},
        headers={"Retry-After": str(seconds_left)},
    )


# added before CORS so CORS wraps it, and the browser can read the 503 from another origin
app.add_middleware(BaseHTTPMiddleware, dispatch=_maintenance_gate)

app.add_middleware(
    CORSMiddleware,
    # the public site and the local dev server
    allow_origins=[
        "https://ilna-academic.com",
        "https://www.ilna-academic.com",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# added last, so it's the outermost and every answer gets the headers, a 503 or a CORS preflight too
app.add_middleware(SecurityHeadersMiddleware)

run_migrations()

with SessionLocal() as _db:
    get_admin_account(_db)


# no public file mount: course files are only served to their owner, by /courses/{id}/materials/{mid}/file

app.include_router(auth_routes.router, prefix="/auth", tags=["Authentication"])
app.include_router(me_routes.router, prefix="/me", tags=["Me"])
app.include_router(notification_routes.router, prefix="/me", tags=["Me"])
app.include_router(meta_routes.router, prefix="/meta", tags=["Meta"])
app.include_router(post_routes.router, prefix="/posts", tags=["Posts"])
app.include_router(reply_routes.router, tags=["Replies"])
app.include_router(report_routes.router, tags=["Reports"])
# before courses: its /courses/{course_id} would otherwise catch /courses/shared-with-me
app.include_router(course_sharing_routes.router, prefix="/courses", tags=["Course sharing"])
app.include_router(course_routes.router, prefix="/courses", tags=["Courses & Study Workspace"])
app.include_router(study_routes.router, prefix="/courses", tags=["Summaries & Quizzes"])
app.include_router(contact_routes.router, prefix="/contact", tags=["Contact"])
app.include_router(friend_routes.router, tags=["Friends"])
app.include_router(maintenance_routes.router, prefix="/admin/maintenance", tags=["Admin"])
app.include_router(admin_course_routes.router, prefix="/admin/courses", tags=["Admin"])
for admin_router in (
    admin_auth_routes,
    admin_user_routes,
    admin_post_routes,
    admin_report_routes,
    admin_message_routes,
    admin_contact_routes,
    admin_log_routes,
):
    app.include_router(admin_router.router, prefix="/admin", tags=["Admin"])


# for uptime checks
@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok"}
