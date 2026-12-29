import hashlib
import json
import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from cryptography.fernet import Fernet, InvalidToken
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import StrictBool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mcp_server.server import endpoint, mcp

from .config import LIMIT, settings
from .db import Job, Resume, Vault, require, session
from .integrations import drive
from .schemas import Input, Preferences, candidate
from .services.contacts import company_key, contacts, import_csv
from .services.jobs import Listing, Search, search, store, view
from .services.matching import rematch
from .services.parsing import Profile, save_profile, upload
from .services.referrals import Referral, Update, history, referral, track
from .services.resumes import TYPES, generate, metadata

app = FastAPI(title="CareerConnect AI", docs_url=None, redoc_url=None, openapi_url=None)
log = logging.getLogger("uvicorn.error")
DB = Annotated[Session, Depends(session, scope="function")]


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
    if req.method in {"POST", "PUT", "PATCH"} and req.url.path.startswith("/api/"):
        if (
            not req.headers.get("content-length", "").isdigit()
            or int(req.headers["content-length"]) > LIMIT + 65536
        ):
            return error(413, "Maximum upload size is 5 MiB")
        if req.headers.get("x-careerconnect") != "1":
            return error(403, "Request header required")
    try:
        res = await call_next(req)
    except Exception as exc:
        log.error(json.dumps({"error": type(exc).__name__}))
        res = error(500, "Operation failed. Check service configuration or retry.")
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
                "status": res.status_code,
                "route": getattr(req.scope.get("route"), "path", "unknown"),
            }
        )
    )
    return res


def session_identity():
    return b"owner:" + hashlib.sha256(settings.app_token.encode()).digest()


def authorize(req: Request):
    auth = req.headers.get("authorization", "")
    if auth:
        if secrets.compare_digest(
            auth.encode(), b"Bearer " + settings.app_token.encode()
        ):
            return
    elif req.url.path != "/api/login":
        try:
            identity = Fernet(settings.token_key).decrypt(
                req.cookies.get("owner", "").encode(), ttl=43200
            )
            if secrets.compare_digest(identity, session_identity()):
                return
        except InvalidToken:
            pass
    raise HTTPException(401, "Sign in required")


api = APIRouter(prefix="/api", dependencies=[Depends(authorize)])


@app.get("/health")
def health():
    from .db import engine

    with engine.connect() as conn:
        conn.exec_driver_sql("SELECT 1")
    return {"ok": True}


@api.post("/login")
def login(response: Response):
    response.set_cookie(
        "owner",
        Fernet(settings.token_key).encrypt(session_identity()).decode(),
        httponly=True,
        secure=settings.base_url.startswith("https:"),
        samesite="lax",
        max_age=43200,
    )
    return {"ok": True}


@app.post("/api/logout")
def logout(response: Response):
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
    return upload(db, file.filename or "", file.file.read(LIMIT + 1))


@api.put("/profile")
def edit_profile(data: Profile, db: DB):
    return save_profile(db, data)


@api.post("/jobs")
def add(data: Listing, db: DB):
    return store(db, data)


@api.post("/search")
def find(data: Search, db: DB):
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
def start(db: DB):
    return {"url": drive.start(db)}


@api.get("/google/callback")
def callback(state: str, code: str, db: DB):
    drive.finish(db, state, code)
    return RedirectResponse("/#integrations")


@api.post("/drive/{resume_id}/{fmt}")
def upload_drive(resume_id: int, fmt: Literal["pdf", "docx"], data: Consent, db: DB):
    return drive.publish(db, resume_id, fmt, **data.model_dump())


@api.post("/contacts")
def import_contacts(file: UploadFile, db: DB):
    return import_csv(db, file.filename or "", file.file.read(LIMIT + 1))


@api.get("/contacts")
def connections(db: DB, company: str = ""):
    return contacts(db, company)


@api.post("/referrals")
def draft(data: Referral, db: DB):
    return referral(db, data)


@api.post("/tracker")
def update(data: Update, db: DB):
    return track(db, data)


@api.get("/workspace")
def workspace(db: DB):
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
        "settings": {
            "demo": settings.demo,
            "drive": bool(db.get(Vault, "google")),
            "configured": drive.configured(),
            "ai": settings.ai_provider,
            "mcp": settings.base_url + "/mcp",
            "oauth": bool(settings.mcp_issuer),
            "alerts": bool(settings.imap_host),
            "boards": settings.job_boards,
        },
    }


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
