"""LinkedIn OpenID Connect. No people search, job or messaging API grants assumed."""

import json
import secrets
import time
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from cryptography.fernet import InvalidToken
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .. import auth
from ..config import settings
from ..db import Account, Audit, LinkedFlow, LinkedIdentity, Session
from ..tenancy import identity
from ..vault import tenant_cipher

ISSUER = "https://www.linkedin.com/oauth"
USERINFO = "https://api.linkedin.com/v2/userinfo"
keys = jwt.PyJWKClient(ISSUER + "/openid/jwks", timeout=6)
public = APIRouter()
private = APIRouter(prefix="/linkedin")


def configured():
    return bool(
        not settings.demo
        and settings.linkedin_client_id
        and settings.linkedin_client_secret
        and settings.linkedin_redirect_uri
        and (
            settings.base_url.startswith("https://")
            or urlsplit(settings.base_url).hostname in ("localhost", "127.0.0.1")
        )
    )


def stamp():
    return int(time.time())


def subject(value):
    if not isinstance(value, str) or not value:
        raise ValueError("Invalid LinkedIn identity")
    return auth.digest(settings.linkedin_client_id + "|" + value)


def userinfo(token):
    res = httpx.get(USERINFO, headers={"Authorization": "Bearer " + token}, timeout=8)
    res.raise_for_status()
    data = res.json()
    profile = {
        k: data[k][:240]
        for k in ("name", "given_name", "family_name", "email")
        if isinstance(data.get(k), str)
    }
    profile["email_verified"] = data.get("email_verified") is True
    return subject(data["sub"]), profile


def exchange(code):
    response = httpx.post(
        ISSUER + "/v2/accessToken",
        data=dict(
            grant_type="authorization_code",
            code=code,
            redirect_uri=settings.linkedin_redirect_uri,
            client_id=settings.linkedin_client_id,
            client_secret=settings.linkedin_client_secret,
        ),
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()
    signed = data["id_token"]
    # The key source, accepted algorithms, issuer and audience are server controlled.
    claims = jwt.decode(
        signed,
        keys.get_signing_key_from_jwt(signed).key,
        algorithms=["RS256"],
        issuer=ISSUER,
        audience=settings.linkedin_client_id,
        options={"require": ["sub", "exp", "iat", "iss", "aud"]},
    )
    if (isinstance(claims["aud"], list) and len(claims["aud"]) != 1) or claims.get(
        "azp", settings.linkedin_client_id
    ) != settings.linkedin_client_id:
        raise ValueError
    token = data["access_token"]
    ttl = int(data["expires_in"])
    if not token or ttl <= 0:
        raise ValueError
    sub, profile = userinfo(token)
    if sub != subject(claims["sub"]):
        raise ValueError
    return sub, {"token": token, "profile": profile}, stamp() + ttl


def seal(uid, data):
    return tenant_cipher(uid, "linkedin").encrypt(json.dumps(data).encode()).decode()


def unseal(row):
    return json.loads(tenant_cipher(row.account, "linkedin").decrypt(row.grant))


def cookie(response, key, value, ttl):
    response.set_cookie(
        key,
        value,
        max_age=ttl,
        httponly=True,
        samesite="lax",
        secure=settings.base_url.startswith("https://"),
    )


def binding(req, uid):
    value = req.cookies.get("owner" if uid == "owner" else "session")
    if not value or req.headers.get("authorization"):
        raise HTTPException(403, "Use a signed-in browser session")
    return auth.digest(value)


def begin(response, uid="", session_digest=""):
    if not configured():
        raise HTTPException(503, "LinkedIn is not configured on this server.")
    state = secrets.token_urlsafe(32)
    browser = secrets.token_urlsafe(32)
    with Session.begin() as db:
        db.execute(delete(LinkedFlow).where(LinkedFlow.expires <= stamp()))
        db.add(
            LinkedFlow(
                id=auth.digest(state),
                browser=auth.digest(browser),
                account=uid,
                binding=session_digest,
                purpose="connect" if uid else "login",
                expires=stamp() + 600,
            )
        )
    cookie(response, "li_browser", browser, 600)
    params = urlencode(
        dict(
            response_type="code",
            client_id=settings.linkedin_client_id,
            redirect_uri=settings.linkedin_redirect_uri,
            state=state,
            scope="openid profile email",
        )
    )
    return {"url": ISSUER + "/v2/authorization?" + params}


@private.post("/connect")
def connect(req: Request, response: Response):
    uid = identity.get()
    auth.limit("linkedin:" + uid)
    return begin(response, uid, binding(req, uid))


@public.post("/api/auth/linkedin/start")
def login(response: Response):
    return begin(response)


def redirect(fragment):
    res = RedirectResponse("/#" + fragment, status_code=303)
    res.delete_cookie("li_browser")
    return res


def consume(req, state):
    browser = req.cookies.get("li_browser")
    if not browser or not state:
        return None
    with Session.begin() as db:
        return db.scalar(
            delete(LinkedFlow)
            .where(
                LinkedFlow.id == auth.digest(state),
                LinkedFlow.browser == auth.digest(browser),
                LinkedFlow.expires > stamp(),
                LinkedFlow.purpose.in_(["login", "connect"]),
            )
            .returning(LinkedFlow)
        )


@public.get("/api/linkedin/callback")
def callback(req: Request, state: str = "", code: str = "", error: str = ""):
    flow = consume(req, state)
    if not flow or not configured():
        return RedirectResponse("/#linkedin/error", status_code=303)
    is_login = flow.purpose == "login"
    failure = "linkedin-error" if is_login else "linkedin/error"
    if error or not code:
        return redirect(failure)
    try:
        if not is_login and binding(req, flow.account) != flow.binding:
            return redirect(failure)
        sub, data, expires = exchange(code)
        with Session.begin() as db:
            if is_login:
                row = db.scalar(
                    select(LinkedIdentity).filter_by(subject=sub).with_for_update()
                )
                if not row or row.account == "owner":
                    return redirect("linkedin-unlinked")
                proof = secrets.token_urlsafe(32)
                db.add(
                    LinkedFlow(
                        id=auth.digest(proof),
                        browser=flow.browser,
                        account=row.account,
                        binding=sub,
                        purpose="finish",
                        expires=stamp() + 180,
                    )
                )
                result = RedirectResponse("/#linkedin-login", status_code=303)
                cookie(result, "li_proof", proof, 180)
            else:
                uid = flow.account
                if uid != "owner" and auth.identify(req, db).id != uid:
                    return redirect(failure)
                row = db.get(LinkedIdentity, uid, with_for_update=True)
                if row and row.subject != sub:
                    return redirect("linkedin/conflict")
                if not row:
                    row = LinkedIdentity(account=uid, subject=sub)
                    db.add(row)
                db.add(Audit(actor=uid, action="linkedin.connected"))
                result = redirect("linkedin/connected")
            row.grant = seal(row.account, data)
            row.expires = expires
        return result
    except IntegrityError:
        return redirect("linkedin/conflict")
    except (
        httpx.HTTPError,
        jwt.PyJWTError,
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        HTTPException,
    ):
        return redirect(failure)


@public.post("/api/auth/linkedin/finish")
def finish(req: Request, response: Response, data: auth.Change):
    if not configured():
        raise HTTPException(403, "LinkedIn sign-in is disabled")
    with Session.begin() as db:
        flow = db.scalar(
            delete(LinkedFlow)
            .where(
                LinkedFlow.id == auth.digest(req.cookies.get("li_proof", "")),
                LinkedFlow.purpose == "finish",
                LinkedFlow.browser == auth.digest(req.cookies.get("li_browser", "")),
                LinkedFlow.expires > stamp(),
            )
            .returning(LinkedFlow)
        )
        if flow:
            user = db.get(Account, flow.account, with_for_update=True)
            row = db.get(LinkedIdentity, flow.account)
            if user and row and row.subject == flow.binding and row.expires > stamp():
                response.delete_cookie("li_browser")
                response.delete_cookie("li_proof")
                return auth.issue(db, user, response, req, data.code)
        raise HTTPException(401, "Start LinkedIn sign-in again")


def status(row):
    result = {
        "configured": configured(),
        "linked": bool(row),
        "expired": False,
        "profile": {},
    }
    if row:
        result.update(expires=row.expires, expired=row.expires <= stamp())
        if not result["expired"] and configured():
            try:
                result["profile"] = unseal(row)["profile"]
            except InvalidToken:
                result["expired"] = True
    return result


@private.get("/profile")
def profile():
    with Session.begin() as db:
        row = db.get(LinkedIdentity, identity.get())
        if row and row.expires <= stamp():
            row.grant = ""
        return status(row)


@private.post("/refresh")
def refresh():
    uid = identity.get()
    auth.limit("linkedin:" + uid)
    with Session.begin() as db:
        row = db.get(LinkedIdentity, uid, with_for_update=True)
        if not configured() or not row or row.expires <= stamp():
            return status(row)
        try:
            grant = unseal(row)
            sub, info = userinfo(grant["token"])
            if row.subject != sub:
                raise ValueError
            row.grant = seal(uid, {"token": grant["token"], "profile": info})
        except (InvalidToken, ValueError, KeyError, TypeError, AttributeError):
            row.expires = 0
        except httpx.HTTPError as exc:
            if not isinstance(
                exc, httpx.HTTPStatusError
            ) or exc.response.status_code not in (401, 403):
                raise HTTPException(
                    502, "LinkedIn is unavailable. Try again later."
                ) from None
            row.expires = 0
        if not row.expires:
            row.grant = ""
        return status(row)


@private.post("/disconnect")
def disconnect(req: Request):
    uid = identity.get()
    binding(req, uid)
    with Session.begin() as db:
        db.execute(delete(LinkedFlow).where(LinkedFlow.account == uid))
        db.execute(delete(LinkedIdentity).where(LinkedIdentity.account == uid))
        db.add(Audit(actor=uid, action="linkedin.disconnected"))
    return status(None)
