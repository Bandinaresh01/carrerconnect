"""Google OAuth state is one-use. The server persists only encrypted credentials."""

import io
import json
import secrets
import time

from cryptography.fernet import Fernet
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

from ..config import settings
from ..db import Job, Resume, Vault, require
from ..services.resumes import TYPES

SCOPE = "https://www.googleapis.com/auth/drive.file"


def cipher():
    return Fernet(settings.token_key)


def put(db, key, value):
    db.merge(
        Vault(key=key, value=cipher().encrypt(json.dumps(value).encode()).decode())
    )


def read(db, key):
    return json.loads(cipher().decrypt(require(db, Vault, key).value))


def configured():
    return bool(settings.google_client_id and settings.google_client_secret)


def flow(verifier):
    if not configured():
        raise ValueError("Set Google OAuth credentials in .env first")
    config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }
    return Flow.from_client_config(
        config,
        scopes=[SCOPE],
        code_verifier=verifier,
        redirect_uri=settings.base_url + "/api/google/callback",
    )


def start(db):
    verifier = secrets.token_urlsafe(60)
    url, state = flow(verifier).authorization_url(
        access_type="offline", prompt="consent"
    )
    put(db, "oauth", dict(state=state, verifier=verifier, expires=time.time() + 600))
    return url


def finish(db, state, code):
    value = read(db, "oauth")
    if time.time() > value["expires"] or not secrets.compare_digest(
        state.encode(), value["state"].encode()
    ):
        raise ValueError("Expired or invalid Google sign-in")
    auth = flow(value["verifier"])
    auth.fetch_token(code=code, timeout=20)
    put(db, "google", json.loads(auth.credentials.to_json()))
    db.delete(require(db, Vault, "oauth"))


def service(db):
    if not db.get(Vault, "google"):
        raise ValueError("Connect Google Drive in Integrations first")
    cred = Credentials.from_authorized_user_info(read(db, "google"), [SCOPE])
    if not cred.valid:
        cred.refresh(Request())
        put(db, "google", json.loads(cred.to_json()))
    return build("drive", "v3", credentials=cred, cache_discovery=False)


def folder(files, parent, name):
    safe = name.replace("\\", "\\\\").replace("'", "\\'")
    mime = "application/vnd.google-apps.folder"
    q = f"name = '{safe}' and mimeType = '{mime}' and '{parent}' in parents and trashed = false"
    matches = files.list(
        q=q, spaces="drive", fields="files(id,shared,ownedByMe)"
    ).execute(num_retries=2)["files"]
    for item in matches:
        if item.get("ownedByMe") and not item.get("shared"):
            return item["id"]
    return files.create(
        body=dict(name=name, mimeType=mime, parents=[parent]), fields="id"
    ).execute()["id"]


def publish(db, resume_id, fmt, *, confirm_upload=False, confirm_public=False):
    if not confirm_upload:
        raise ValueError("Confirm the Drive upload first")
    row = require(db, Resume, resume_id)
    job = require(db, Job, row.job_id).data
    item = dict(row.drive.get(fmt, {}))
    if item and (item["public"] or not confirm_public):
        return item
    drive = service(db)
    if not item:
        files = drive.files()
        parent = "root"
        for name in ("CareerConnect AI", job["company"], job["title"]):
            parent = folder(files, parent, name)
        media = MediaIoBaseUpload(io.BytesIO(getattr(row, fmt)), mimetype=TYPES[fmt])
        body = {"name": f"Resume-{resume_id}-v{row.version}.{fmt}", "parents": [parent]}
        item = files.create(
            body=body, media_body=media, fields="id,name,webViewLink,mimeType,shared"
        ).execute()
        item["public"] = False
    if confirm_public and not item["public"]:
        drive.permissions().create(
            fileId=item["id"],
            body={"type": "anyone", "role": "reader", "allowFileDiscovery": False},
            fields="id",
        ).execute()
        item["public"] = True
    row.drive = {**row.drive, fmt: item}
    return item
