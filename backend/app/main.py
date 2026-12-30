import hashlib
import json
import logging
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from cryptography.fernet import Fernet, InvalidToken
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import EmailStr, Field, PositiveInt, StrictBool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from mcp_server.server import endpoint, mcp

from . import auth
from .config import LIMIT, settings
from .db import (
    Job,
    Login,
    Record,
    Resume,
    Session,
    Vault,
    record,
    records,
    require,
    session,
)
from .integrations import drive, gmail, linkedin
from .schemas import Input, Preferences, candidate
from .services import analytics, intelligence, networking, referrals, sharing
from .services.contacts import Evidence, annotate, company_key, contacts, import_csv
from .services.jobs import Listing, Search, search, store, view
from .services.matching import rematch
from .services.parsing import Profile, save_profile, upload
from .services.referrals import Referral, Update, history, referral, track
from .services.resumes import TYPES, generate, metadata
from .tenancy import identity
from .worker import schedule, submit

app = FastAPI(title="CareerConnect AI", docs_url=None, redoc_url=None, openapi_url=None)
CORS_ORIGINS = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
if CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CareerConnect"],
    )
log = logging.getLogger("uvicorn.error")
for name in (
    "httpx",
    "httpx2",
    "httpcore",
    "googleapiclient.http",
    "googleapiclient.discovery",
):
    logging.getLogger(name).setLevel(logging.ERROR)
DB = Annotated[OrmSession, Depends(session, scope="function")]


def error(code, msg):
    return JSONResponse({"detail": msg}, status_code=code)


@app.exception_handler(ValueError)
async def invalid(_, exc):
    return error(
        400, str(exc) if type(exc) is ValueError else "Check the supplied data"
    )


@app.exception_handler(IntegrityError)
async def conflict(*_):
    return error(409, "A concurrent change occurred. Refresh and retry.")


@app.exception_handler(RequestValidationError)
async def validation(_, exc):
    return error(422, "Invalid input for " + str(exc.errors()[0]["loc"][-1]))


@app.middleware("http")
async def guard(req: Request, call_next):
    started = time.perf_counter()
    if req.method in {"POST", "PUT", "PATCH", "DELETE"} and req.url.path.startswith(
        "/api/"
    ):
        if (
            not req.headers.get("content-length", "").isdigit()
            or int(req.headers["content-length"]) > LIMIT + 65536
        ):
            return error(413, "Maximum upload size is 5 MiB")
        if (
            settings.production
            and req.headers.get("origin", settings.base_url) not in {settings.base_url, *CORS_ORIGINS}
        ):
            return error(403, "Untrusted origin")
        if req.headers.get("x-careerconnect") != "1":
            return error(403, "Request header required")
    if (
        not settings.demo
        and req.method == "POST"
        and (req.url.path.startswith("/api/auth/") or req.url.path == "/api/login")
    ):
        try:
            from starlette.concurrency import run_in_threadpool

            await run_in_threadpool(auth.limit, "ip:" + req.client.host, 35, 300)
        except HTTPException as exc:
            return error(exc.status_code, exc.detail)
    try:
        res = await call_next(req)
    except Exception as exc:
        log.error(json.dumps({"error": type(exc).__name__}))
        res = error(500, "Operation failed. Check service configuration or retry.")
    if settings.production:
        res.headers["Strict-Transport-Security"] = "max-age=31536000"
    res.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'; object-src 'none'; base-uri 'none'",
        }
    )
    log.info(
        json.dumps(
            {
                "method": req.method,
                "ms": round(1000 * (time.perf_counter() - started)),
                "status": res.status_code,
                "route": getattr(req.scope.get("route"), "path", "unknown"),
            }
        )
    )
    return res


def session_identity():
    return b"owner:" + hashlib.sha256(settings.app_token.encode()).digest()


def authenticate(req):
    from .db import Account

    bearer = req.headers.get("authorization", "")
    with Session.begin() as db:
        if bearer.startswith("Bearer "):
            return db.scalar(
                select(Account.id).filter_by(
                    api_key=auth.digest(bearer[7:]), verified=True
                )
            )
        return auth.identify(req, db).id


async def authorize(req: Request):
    from starlette.concurrency import run_in_threadpool

    identity.set("owner")
    auth = req.headers.get("authorization", "")
    if auth:
        if secrets.compare_digest(
            auth.encode(), b"Bearer " + settings.app_token.encode()
        ):
            return
    elif req.url.path != "/api/login":
        try:
            owner_proof = Fernet(settings.token_key).decrypt(
                req.cookies.get("owner", "").encode(), ttl=43200
            )
            if secrets.compare_digest(owner_proof, session_identity()):
                return
        except InvalidToken:
            pass
    if req.url.path != "/api/login" and (
        auth.startswith("Bearer ") or (not auth and req.cookies.get("session"))
    ):
        uid = await run_in_threadpool(authenticate, req)
        if uid:
            identity.set(uid)
            return
    raise HTTPException(401, "Sign in required")


api = APIRouter(prefix="/api", dependencies=[Depends(authorize)])


@app.get("/health")
def health():
    from .db import engine

    with engine.connect() as conn:
        conn.exec_driver_sql("SELECT 1")
    return {"ok": True}


@app.get("/ready")
def ready():
    health()
    if settings.redis_url and not settings.demo:
        from redis import Redis

        with Redis.from_url(
            settings.redis_url, socket_connect_timeout=2, socket_timeout=2
        ) as broker:
            broker.ping()
    return {"ok": True}


@api.post("/login")
def login(response: Response):
    response.delete_cookie("session")
    response.set_cookie(
        "owner",
        Fernet(settings.token_key).encrypt(session_identity()).decode(),
        httponly=True,
        secure=settings.base_url.startswith("https:"),
        samesite="none" if CORS_ORIGINS else "lax",
        max_age=43200,
    )
    return {"ok": True}


@app.post("/api/logout")
def logout(response: Response, req: Request):
    if req.cookies.get("session") and not settings.demo:
        with Session.begin() as db:
            row = db.get(Login, auth.digest(req.cookies["session"]))
            if row:
                db.delete(row)
    response.delete_cookie("session")
    response.delete_cookie("li_browser")
    response.delete_cookie("li_proof")
    response.delete_cookie("owner")
    return {"ok": True}


@api.get("/profile")
def profile(db: DB):
    row = candidate(db)
    return {
        "preferences": row.preferences,
        "profile": row.profile,
        "filename": row.filename,
    }


@api.put("/preferences")
def preferences(data: Preferences, db: DB):
    candidate(db).preferences = data.model_dump()
    rematch(db)
    return profile(db)


@api.post("/master")
def master(file: UploadFile, db: DB):
    content = file.file.read(LIMIT + 1)
    if settings.redis_url and not settings.demo:
        if not content or len(content) > LIMIT:
            raise ValueError("Choose a non-empty resume up to 5 MiB")
        sealed = drive.cipher(db).encrypt(content).decode()
        return submit(db, "master", [file.filename or "", sealed])
    return upload(db, file.filename or "", content)


@api.put("/profile")
def edit_profile(data: Profile, db: DB):
    return save_profile(db, data)


@api.post("/jobs")
def add(data: Listing, db: DB):
    return store(db, data)


@api.post("/search")
def find(data: Search, db: DB):
    if settings.redis_url and not settings.demo:
        return submit(db, "search", data.model_dump())
    return search(db, data)


@api.put("/jobs/{job_id}/save")
def save(job_id: int, saved: bool, db: DB):
    job = require(db, Job, job_id)
    job.saved = saved
    return view(job)


@api.get("/jobs/{job_id}")
def details(job_id: int, db: DB):
    return view(require(db, Job, job_id))


@api.post("/jobs/{job_id}/resumes")
def create_version(job_id: int, db: DB):
    if settings.redis_url and not settings.demo:
        return submit(db, "resume", [job_id])
    return generate(db, job_id)


@api.get("/resumes/{resume_id}/{fmt}")
def download(resume_id: int, fmt: Literal["pdf", "docx"], db: DB):
    row = require(db, Resume, resume_id)
    if settings.demo and not row.pdf:
        from .services.resumes import render

        row.pdf, row.docx = render(row.snapshot["sections"])
    return Response(
        getattr(row, fmt),
        media_type=TYPES[fmt],
        headers={
            "Content-Disposition": f'attachment; filename="resume-{row.job_id}-v{row.version}.{fmt}"'
        },
    )


class Consent(Input):
    confirm_upload: StrictBool = False
    confirm_public: StrictBool = False


@api.post("/google/start")
def start(db: DB, kind: Literal["google", "gmail", "drafts"] = "google"):
    return {"url": drive.start(db, kind)}


@api.get("/google/callback")
def callback(state: str, code: str, db: DB):
    drive.finish(db, state, code)
    return RedirectResponse("/#integrations")


@api.post("/drive/{resume_id}/{fmt}")
def upload_drive(resume_id: int, fmt: Literal["pdf", "docx"], data: Consent, db: DB):
    if settings.redis_url and not settings.demo:
        return submit(db, "drive", [resume_id, fmt, data.model_dump()])
    return drive.publish(db, resume_id, fmt, **data.model_dump())


@api.post("/contacts")
def import_contacts(file: UploadFile, db: DB):
    return import_csv(db, file.filename or "", file.file.read(LIMIT + 1))


@api.get("/contacts")
def connections(
    db: DB,
    company: str = "",
    job_id: PositiveInt | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
):
    from .services.intelligence import ranked

    rows = ranked(db, require(db, Job, job_id)) if job_id else contacts(db, company)
    return rows[offset : offset + limit]


@api.put("/contacts/{contact_id}/evidence")
def evidence(contact_id: PositiveInt, data: Evidence, db: DB):
    return annotate(db, contact_id, data)


@api.get("/linkedin/companies")
def company_dashboard(db: DB):
    return intelligence.companies(db)


@api.get("/linkedin/discovery")
def recommendations(db: DB):
    return intelligence.discovery(db)


@api.post("/linkedin/jobs")
def linkedin_job(data: networking.JobCard, db: DB):
    return networking.save(db, data)


@api.post("/linkedin/outreach")
def linkedin_outreach(data: networking.Generation, db: DB):
    return networking.draft(db, data)


@api.post("/linkedin/invitations")
def linkedin_invitation(data: networking.Invitation, db: DB):
    return networking.prepare(db, data)


@api.post("/referrals")
def draft(data: Referral, db: DB):
    return referral(db, data)


@api.post("/tracker")
def update(data: Update, db: DB):
    return track(db, data)


@api.get("/workspace")
def workspace(db: DB):
    linked = False
    if not settings.demo:
        from .db import LinkedIdentity

        with Session.begin() as control:
            linked = control.get(LinkedIdentity, identity.get()) is not None
    return {
        **profile(db),
        "jobs": [
            dict(**view(j), key=company_key(j.data["company"]))
            for j in db.scalars(select(Job).order_by(Job.id.desc()))
        ],
        "resumes": [
            metadata(r) for r in db.scalars(select(Resume).order_by(Resume.id.desc()))
        ],
        "contacts": contacts(db),
        "history": history(db),
        "links": sharing.links(db),
        "schedule": schedule(db),
        "notifications": records(db, "notification", 20),
        "queue": records(db, "invitation", 200),
        "stats": analytics.stats(db),
        "mail": records(db, "mail", 30),
        "sync": records(db, "sync", 20),
        "tasks": [
            {k: r[k] for k in ("action", "status", "recorded")}
            for r in records(db, "task", 10)
        ],
        "settings": {
            "demo": settings.demo,
            "linkedin": linked,
            "member": identity.get() != "owner",
            "drive": bool(db.get(Vault, "google")),
            "configured": drive.configured(),
            "gmail": bool(db.get(Vault, "gmail")),
            "drafts": bool(db.get(Vault, "drafts")),
            "storage": settings.storage_provider,
            "workers": bool(settings.redis_url),
            "ai": settings.ai_provider,
            "mcp": settings.base_url + "/mcp",
            "oauth": bool(settings.mcp_issuer),
            "alerts": bool(settings.imap_host) and identity.get() == "owner",
            "boards": settings.job_boards,
            "can_refresh": bool(
                settings.job_boards.strip()
                or (settings.adzuna_id and settings.adzuna_key)
            ),
        },
    }


class ShareAction(Input):
    days: int = Field(default=0, ge=0, le=365)
    approve: StrictBool = False


class NewLink(ShareAction):
    resume_id: PositiveInt
    fmt: Literal["pdf", "docx"] = "pdf"
    days: int = Field(default=14, ge=1, le=365)


@api.post("/cloud/{resume_id}/{fmt}")
def cloud(resume_id: int, fmt: Literal["pdf", "docx"], data: Consent, db: DB):
    if settings.demo:
        raise ValueError("Disabled in demo")
    if settings.redis_url and not settings.demo:
        return submit(db, "cloud", [resume_id, fmt, data.confirm_upload])
    return sharing.upload(db, resume_id, fmt, data.confirm_upload)


@api.get("/links")
def list_links(db: DB):
    return sharing.links(db)


@api.post("/links")
def make_link(data: NewLink, db: DB):
    if settings.demo:
        raise ValueError("Disabled in demo")
    if settings.redis_url and not settings.demo:
        return submit(db, "share", [data.resume_id, data.fmt, data.days, data.approve])
    return sharing.create(db, data.resume_id, data.fmt, data.days, data.approve)


@api.post("/links/{key}")
def modify_link(key: str, data: ShareAction, db: DB):
    if data.days and not data.approve:
        raise ValueError("Confirm renewal")
    return sharing.change(db, key, data.days)


@app.get("/r/{key}")
def read_share(key: str):
    if settings.demo:
        raise HTTPException(404)
    try:
        data, fmt = sharing.public(key)
    except Exception:
        raise HTTPException(404, "Link unavailable") from None
    return Response(
        data,
        media_type=TYPES[fmt],
        headers={
            "Content-Disposition": f'attachment; filename="resume.{fmt}"',
            "X-Robots-Tag": "noindex, nofollow",
        },
    )


class Draft(Input):
    job_id: PositiveInt
    to: EmailStr
    follow_up: bool = False
    confirm: StrictBool = False


@api.post("/gmail/sync")
def ingest_mail(db: DB):
    if settings.demo:
        raise ValueError("Disabled in demo")
    if settings.redis_url and not settings.demo:
        return submit(db, "mail", [])
    return gmail.ingest(db)


@api.post("/gmail/draft")
def make_draft(data: Draft, db: DB):
    if not data.confirm or settings.demo:
        raise ValueError("Approve draft creation first")
    if settings.redis_url and not settings.demo:
        return submit(db, "draft", [data.job_id, data.to, data.follow_up])
    return gmail.draft(db, data.job_id, data.to, data.follow_up)


@api.post("/drive/{resume_id}/{fmt}/revoke")
def unshare(resume_id: int, fmt: Literal["pdf", "docx"], data: Consent, db: DB):
    if not data.confirm_upload or settings.demo:
        raise ValueError("Approve revocation first")
    if settings.redis_url and not settings.demo:
        return submit(db, "revoke", [resume_id, fmt])
    return drive.revoke(db, resume_id, fmt)


@api.get("/activity/{kind}")
def activity(
    kind: Literal["mail", "invitation", "notification", "sync", "task"],
    db: DB,
    offset: int = Query(0, ge=0),
    limit: int = Query(60, ge=1, le=200),
):
    rows = records(db, kind, limit, offset)
    return (
        [{k: v for k, v in row.items() if k not in {"args", "result"}} for row in rows]
        if kind == "task"
        else rows
    )


@api.post("/queue")
def prepare_invitation(data: Referral, db: DB):
    return referrals.prepare(db, data, reviewed=True)


@api.post("/queue/drafts")
def bulk_drafts(data: referrals.Batch, db: DB):
    return referrals.batch(db, data)


@api.post("/queue/{key}/transition")
def transition(key: str, data: referrals.Transition, db: DB):
    return referrals.transition(db, key, data)


@api.post("/queue/{key}/sent")
def mark_sent(key: str, db: DB):
    return referrals.sent(db, key)


@api.get("/statistics")
def stats(db: DB):
    return analytics.stats(db)


@api.get("/export")
def export(db: DB):
    return Response(
        analytics.export(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="applications.csv"'},
    )


class Schedule(Input):
    enabled: bool
    hour: int = Field(ge=0, le=23)
    alerts: bool = False
    reminders: bool = True


@api.put("/schedule")
def schedule_work(data: Schedule, db: DB):
    if data.enabled and (not settings.redis_url or settings.demo):
        raise ValueError("Configure Redis and workers first")
    record(db, "preferences", data.model_dump(), "preferences")
    return data


@api.get("/tasks/{key}")
def status(key: str, db: DB):
    item = require(db, Record, key)
    if item.kind != "task":
        raise ValueError("Invalid task")
    return {k: v for k, v in item.data.items() if k != "args"}


if not settings.demo:
    app.include_router(auth.router)
    api.include_router(linkedin.private)
    app.include_router(linkedin.public)
app.include_router(api)


@asynccontextmanager
async def lifespan(_):
    async with mcp.session_manager.run():
        yield


app.router.lifespan_context = lifespan


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


dist = Path("frontend/dist")
if dist.is_dir():

    @app.get("/")
    def ui():
        return FileResponse(dist / "index.html")

    app.mount("/assets", StaticFiles(directory=dist / "assets"))
    app.mount("/photos", StaticFiles(directory=dist / "photos", check_dir=False))
if settings.demo:
    from .demo import install_demo

    install_demo(app, authorize, session)
else:
    app.mount("/", endpoint)
