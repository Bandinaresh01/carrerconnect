"""Control-plane authentication. A browser never supplies a tenant identifier."""

import hashlib
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from pathlib import Path
from typing import Literal

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from argon2.low_level import Type
from cryptography.fernet import Fernet
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select

from .config import settings
from .db import Account, Audit, LinkedFlow, LinkedIdentity, Login, Session, Window
from .tenancy import provision

router = APIRouter(prefix="/api/auth")
hasher = PasswordHasher(type=Type.ID)
dummy = hasher.hash(secrets.token_urlsafe())


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def limit(key, maximum=10, seconds=300):
    """Atomic fixed window counters, shared by app replicas."""
    from sqlalchemy.dialects.postgresql import insert as pg
    from sqlalchemy.dialects.sqlite import insert as lite

    now = int(time.time())
    with Session.begin() as db:
        db.execute(delete(Window).where(Window.until <= now))
        insert = pg if db.bind.dialect.name == "postgresql" else lite
        n = db.scalar(
            insert(Window)
            .values(key=digest(key), count=1, until=now + seconds)
            .on_conflict_do_update(
                index_elements=["key"], set_={"count": Window.count + 1}
            )
            .returning(Window.count)
        )
    if n > maximum:
        raise HTTPException(429, "Too many attempts. Try again later.")


def check(user, password):
    try:
        return hasher.verify(user.password if user else dummy, password)
    except VerificationError:
        return False


def mail(address, kind, token):
    message = EmailMessage()
    message["To"] = address
    message["From"] = settings.mail_from or "local@localhost"
    message["Subject"] = "CareerConnect account " + kind
    message.set_content(
        f"Use this one-time link within 20 minutes to {kind} your account.\n{settings.base_url}/#{kind}/{token}"
    )
    if not settings.smtp_host:
        if settings.production:
            raise ValueError("SMTP is required")
        folder = Path(settings.local_outbox)
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        import os

        with os.fdopen(
            os.open(
                folder / (secrets.token_hex(10) + ".eml"),
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            ),
            "wb",
        ) as f:
            f.write(message.as_bytes())
        return
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(message)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(default="", max_length=256)
    code: str = Field(default="", max_length=100)


class Proof(BaseModel):
    token: str = Field(min_length=24, max_length=4096)
    password: str = Field(default="", max_length=256)
    code: str = Field(default="", max_length=100)


def password_hash(value):
    if len(value) < 12:
        raise ValueError("Use at least 12 characters")
    return hasher.hash(value)


def verify_factor(user, code):
    if not user.otp:
        return
    if digest(code) in user.recovery:
        user.recovery = [v for v in user.recovery if v != digest(code)]
        return
    step = int(time.time()) // 30
    secret = Fernet(settings.token_key).decrypt(user.otp).decode()
    if step <= user.last_step or not pyotp.TOTP(secret).verify(code):
        raise HTTPException(401, "Enter a fresh authenticator or recovery code")
    user.last_step = step


def issue(db, user, response, req, code):
    if not user.verified:
        raise HTTPException(403, "Verify your email first")
    verify_factor(user, code)
    token = secrets.token_urlsafe(32)
    db.execute(delete(Login).where(Login.until <= time.time()))
    db.add(
        Login(
            id=digest(token),
            account=user.id,
            until=int(time.time()) + 43200,
            client=req.headers.get("user-agent", "")[:120],
        )
    )
    db.add(Audit(actor=user.id, action="login"))
    response.delete_cookie("owner")
    response.set_cookie(
        "session",
        token,
        httponly=True,
        secure=settings.base_url.startswith("https:"),
        samesite="none" if settings.cors_allowed_origins else "lax",
        max_age=43200,
    )
    return {"ok": True}


def identify(req, db):
    sid = digest(req.cookies.get("session", ""))
    result = db.scalar(
        select(Account)
        .join(Login)
        .where(Login.id == sid, Login.until > time.time(), Account.verified.is_(True))
    )
    if not result:
        raise HTTPException(401, "Sign in required")
    return result


@router.post("/start/{kind}")
def start(
    kind: Literal["register", "forgot", "login"],
    data: Credentials,
    req: Request,
    response: Response,
):
    address = str(data.email).lower()
    limit("email:" + address)
    with Session.begin() as db:
        user = db.scalar(select(Account).filter_by(email=address).with_for_update())
        if kind == "login":
            if not check(user, data.password):
                raise HTTPException(401, "Invalid login")
            return issue(db, user, response, req, data.code)
        if kind == "register":
            if not settings.registration:
                raise HTTPException(403, "Registration disabled")
            encoded = password_hash(data.password)
            if user and user.verified:
                return {"ok": True}
            if not user:
                user = Account(
                    id=secrets.token_hex(16), email=address, password=encoded
                )
                db.add(user)
            user.password = encoded
        elif not user or not user.verified:
            return {"ok": True}
        token = secrets.token_urlsafe(32)
        action = "verify" if kind == "register" else "reset"
        user.challenge = digest(action + token)
        user.deadline = int(time.time()) + 1200
        if settings.redis_url:
            from sqlalchemy import event

            from .worker import deliver_account_mail

            # Never place a raw login challenge in the broker.
            sealed = Fernet(settings.token_key).encrypt(token.encode()).decode()
            event.listen(
                db,
                "after_commit",
                lambda _: deliver_account_mail.delay(action, sealed),
                once=True,
            )
        else:
            mail(address, action, token)
    return {"ok": True}


@router.post("/finish/{kind}")
def finish(kind: Literal["verify", "reset"], data: Proof):
    with Session.begin() as db:
        user = db.scalar(
            select(Account)
            .filter_by(challenge=digest(kind + data.token))
            .with_for_update()
        )
        if not user or user.deadline < time.time():
            raise ValueError("Link invalid or expired")
        if kind == "reset":
            user.password = password_hash(data.password)
            user.connector = None
            user.api_key = None
            db.execute(delete(Login).where(Login.account == user.id))
            db.execute(delete(LinkedFlow).where(LinkedFlow.account == user.id))
        else:
            provision(db, user.id)
            user.verified = True
        user.challenge = None
        db.add(Audit(actor=user.id, action=kind))
    return {"ok": True}


def google(data: Proof, req: Request, response: Response):
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2.id_token import verify_oauth2_token

    if not settings.google_client_id:
        raise ValueError("Google sign-in is not configured")
    info = verify_oauth2_token(data.token, GoogleRequest(), settings.google_client_id)
    if not info.get("email_verified"):
        raise ValueError("Unverified Google address")
    address = info["email"].lower()
    if not (address.endswith("@gmail.com") or info.get("hd")):
        raise ValueError("Verify this email with password sign-in")
    with Session.begin() as db:
        user = db.scalar(select(Account).filter_by(email=address).with_for_update())
        if not user:
            if not settings.registration:
                raise HTTPException(403)
            user = Account(
                id=secrets.token_hex(16),
                email=address,
                password=hasher.hash(secrets.token_urlsafe()),
                verified=True,
            )
            db.add(user)
            db.flush()
            provision(db, user.id)
        return issue(db, user, response, req, data.code)


@router.get("/me")
def me(req: Request):
    with Session.begin() as db:
        u = identify(req, db)
        return dict(
            email=u.email,
            role=u.role,
            totp=bool(u.otp),
            api_key=bool(u.api_key),
            connector=bool(u.connector),
            sessions=[
                dict(
                    client=s.client,
                    until=s.until,
                    current=s.id == digest(req.cookies["session"]),
                )
                for s in db.scalars(
                    select(Login).where(
                        Login.account == u.id, Login.until > time.time()
                    )
                )
            ],
        )


class Change(BaseModel):
    password: str = Field(default="", max_length=256)
    code: str = Field(default="", max_length=100)
    setup: str = Field(default="", max_length=512)
    permission: Literal["read", "write", "share"] = "read"


@router.post("/security/{action}")
def security(
    action: Literal[
        "enroll",
        "activate",
        "disable",
        "logout-all",
        "delete",
        "app-token",
        "app-revoke",
        "token",
        "revoke",
    ],
    req: Request,
    data: Change,
    response: Response,
):
    from .tenancy import destroy

    limit("security:" + digest(req.cookies.get("session", "")), 12, 300)

    with Session.begin() as db:
        u = db.get(Account, identify(req, db).id, with_for_update=True)
        db.add(Audit(actor=u.id, action=action))
        if action in ("logout-all", "activate", "disable"):
            db.execute(delete(LinkedFlow).where(LinkedFlow.account == u.id))
        if action == "logout-all":
            db.execute(delete(Login).where(Login.account == u.id))
            response.delete_cookie("session")
            return {"ok": True}
        if not check(u, data.password):
            raise HTTPException(401, "Confirm your password")
        verify_factor(u, data.code)
        cipher = Fernet(settings.token_key)
        if action == "enroll" and not u.otp:
            raw = pyotp.random_base32()
            return {
                "secret": raw,
                "setup": cipher.encrypt((u.id + ":" + raw).encode()).decode(),
            }
        if action == "activate" and not u.otp:
            uid, raw = cipher.decrypt(data.setup, ttl=600).decode().split(":")
            if uid != u.id or not pyotp.TOTP(raw).verify(data.code):
                raise ValueError("Incorrect authenticator code")
            u.otp = cipher.encrypt(raw.encode()).decode()
            u.last_step = int(time.time()) // 30
            codes = [secrets.token_hex(8) for _ in range(8)]
            u.recovery = [digest(c) for c in codes]
            db.execute(
                delete(Login).where(
                    Login.account == u.id, Login.id != digest(req.cookies["session"])
                )
            )
            u.connector = None
            u.api_key = None
            return {"recovery": codes}
        if action == "disable":
            u.last_step = 0
            u.otp = ""
            u.recovery = []
        if action == "app-token":
            value = secrets.token_urlsafe(32)
            u.api_key = digest(value)
            return {"app_token": value}
        if action == "app-revoke":
            u.api_key = None
        if action == "token":
            value = secrets.token_urlsafe(32)
            u.connector = digest(value)
            u.permission = data.permission
            return {"token": value}
        if action == "revoke":
            u.connector = None
        if action == "delete":
            db.execute(delete(Login).where(Login.account == u.id))

            db.execute(delete(LinkedIdentity).where(LinkedIdentity.account == u.id))
            db.execute(delete(LinkedFlow).where(LinkedFlow.account == u.id))
            destroy(db, u.id)
            db.delete(u)
            response.delete_cookie("session")
    return {"ok": True}


@router.get("/audit")
def audit(req: Request):
    with Session.begin() as db:
        u = identify(req, db)
        if u.role != "admin":
            raise HTTPException(403, "Administrator access required")
        return [
            {"actor": a.actor, "action": a.action, "created": a.created}
            for a in db.scalars(select(Audit).order_by(Audit.id.desc()).limit(100))
        ]


@router.get("/options")
def options():
    from .integrations.linkedin import configured

    return {
        "linkedin": configured(),
        "registration": settings.registration,
        "google": bool(settings.google_client_id and settings.google_client_secret),
    }


@router.post("/google/start")
def start_google(response: Response):
    if not settings.google_client_id or not settings.google_client_secret:
        raise ValueError("Google sign-in is not configured")
    import base64
    from urllib.parse import urlencode

    state = secrets.token_urlsafe()
    verifier = secrets.token_urlsafe(60)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    response.set_cookie(
        "signin",
        Fernet(settings.token_key).encrypt((state + ":" + verifier).encode()).decode(),
        httponly=True,
        samesite="lax",
        secure=settings.base_url.startswith("https:"),
        max_age=600,
    )
    params = urlencode(
        dict(
            client_id=settings.google_client_id,
            redirect_uri=settings.base_url + "/api/auth/callback",
            scope="openid email",
            response_type="code",
            state=state,
            code_challenge_method="S256",
            code_challenge=challenge,
        )
    )
    return {"url": "https://accounts.google.com/o/oauth2/v2/auth?" + params}


@router.get("/callback")
def google_callback(req: Request, state: str, code: str):
    import httpx
    from fastapi.responses import RedirectResponse

    expected, verifier = (
        Fernet(settings.token_key)
        .decrypt(req.cookies.get("signin", ""), ttl=600)
        .decode()
        .split(":")
    )
    if not secrets.compare_digest(expected, state):
        raise ValueError("Invalid Google state")
    r = httpx.post(
        "https://oauth2.googleapis.com/token",
        data=dict(
            code=code,
            code_verifier=verifier,
            grant_type="authorization_code",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            redirect_uri=settings.base_url + "/api/auth/callback",
        ),
        timeout=15,
    )
    r.raise_for_status()
    response = RedirectResponse("/#google")
    response.delete_cookie("signin")
    response.set_cookie(
        "google_proof",
        Fernet(settings.token_key).encrypt(r.json()["id_token"].encode()).decode(),
        httponly=True,
        samesite="lax",
        secure=settings.base_url.startswith("https:"),
        max_age=180,
    )
    return response


@router.post("/google/finish")
def finish_google(data: Change, req: Request, response: Response):
    raw = Fernet(settings.token_key).decrypt(
        req.cookies.get("google_proof", ""), ttl=180
    )
    response.delete_cookie("google_proof")
    return google(Proof(token=raw.decode(), code=data.code), req, response)
