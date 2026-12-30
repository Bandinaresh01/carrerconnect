import pyotp
import pytest

from backend.app import auth
from backend.app.config import settings


@pytest.fixture
def signup(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "tenant_dir", str(tmp_path))
    messages = []
    monkeypatch.setattr(auth, "mail", lambda email, kind, token: messages.append(token))
    client.headers.pop("authorization", None)

    def create(name):
        client.cookies.clear()
        credentials = {
            "email": name + "@example.com",
            "password": "test password for " + name,
        }
        assert client.post("/api/auth/start/register", json=credentials).is_success
        assert client.post("/api/auth/start/login", json=credentials).status_code == 403
        assert client.post(
            "/api/auth/finish/verify", json={"token": messages[-1]}
        ).is_success
        assert client.post("/api/auth/start/login", json=credentials).is_success
        return credentials

    return create, messages


def test_registration(client, signup):
    create, messages = signup
    cred = create("alpha")
    assert client.get("/api/auth/audit").status_code == 403
    assert client.post("/api/auth/start/forgot", json=cred).is_success
    proof = {"token": messages[-1], "password": "the new long password"}
    assert client.post("/api/auth/finish/reset", json=proof).is_success
    assert client.post("/api/auth/finish/reset", json=proof).status_code == 400
    assert client.get("/api/workspace").status_code == 401
    assert client.post(
        "/api/auth/start/login", json={**cred, "password": proof["password"]}
    ).is_success


def test_mfa(client, signup):
    cred = signup[0]("second")
    data = {"password": cred["password"]}
    result = client.post("/api/auth/security/enroll", json=data).json()
    response = client.post(
        "/api/auth/security/activate",
        json={
            **data,
            "code": pyotp.TOTP(result["secret"]).now(),
            "setup": result["setup"],
        },
    )
    code = response.json()["recovery"][0]
    client.post("/api/auth/security/logout-all", json={})
    assert client.post("/api/auth/start/login", json=cred).status_code == 401
    assert client.post("/api/auth/start/login", json={**cred, "code": code}).is_success
    assert (
        client.post("/api/auth/start/login", json={**cred, "code": code}).status_code
        == 401
    )


def test_personal_routes(client, signup):
    from .test_contacts import CSV
    from .test_resumes import version

    create, _ = signup
    create("one")
    version(client)
    client.post("/api/contacts", files={"file": ("Connections.csv", CSV)})
    client.post("/api/tracker", json={"job_id": 1, "status": "Applied"})
    cookie = client.cookies.get("session")
    create("two")
    d = client.get("/api/workspace").json()
    assert d["jobs"] == d["resumes"] == d["contacts"] == d["history"] == []
    assert client.get("/api/resumes/1/pdf").status_code == 400
    client.cookies.clear()
    client.cookies.set("session", cookie)
    assert client.get("/api/resumes/1/pdf").content.startswith(b"%PDF")


def test_mcp_tenants(client, signup):
    tokens = []
    for name in ["alice", "bob"]:
        cred = signup[0](name)
        client.put("/api/profile", json={"name": name})
        tokens.append(
            client.post(
                "/api/auth/security/token", json={"password": cred["password"]}
            ).json()["token"]
        )
    for token, name in zip(tokens, ["alice", "bob"], strict=True):

        def call(tool, secret=token):
            return client.post(
                "/mcp",
                headers={
                    "host": "localhost:3000",
                    "accept": "application/json, text/event-stream",
                    "authorization": "Bearer " + secret,
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": tool, "arguments": {}},
                },
            ).json()["result"]

        assert (
            call("get_candidate_profile")["structuredContent"]["profile"]["name"]
            == name
        )
        assert call("search_jobs")["isError"]


def test_personal_api_key(client, signup):
    keys = []
    for name in ("alpha", "beta"):
        credentials = signup[0](name)
        assert client.put("/api/profile", json={"name": name}).is_success
        data = {"password": credentials["password"]}
        keys.append(
            client.post("/api/auth/security/app-token", json=data).json()["app_token"]
        )

    def profile(key):
        return client.get("/api/profile", headers={"Authorization": "Bearer " + key})

    assert profile(keys[0]).json()["profile"]["name"] == "alpha"
    assert profile(keys[1]).json()["profile"]["name"] == "beta"
    replacement = client.post("/api/auth/security/app-token", json=data).json()[
        "app_token"
    ]
    assert profile(keys[1]).status_code == 401 and profile(replacement).is_success
    assert client.post("/api/auth/security/app-revoke", json=data).is_success
    assert profile(replacement).status_code == 401 and profile(keys[0]).is_success
    assert client.post("/api/auth/security/delete", json=data).is_success
    assert client.get("/api/profile").status_code == 401 and profile(keys[0]).is_success


def test_cloud_boundary(client, signup, monkeypatch):
    from unittest.mock import MagicMock

    from sqlalchemy import select

    from backend.app.db import Account, Session
    from backend.app.integrations import drive
    from backend.app.services import sharing
    from backend.app.tenancy import routed

    from .test_resumes import version

    monkeypatch.setattr(settings, "short_origin", "https://cv.example.org")
    monkeypatch.setattr(settings, "storage_provider", "s3")
    bucket = MagicMock()
    monkeypatch.setattr(sharing, "s3", lambda: bucket)
    cred = signup[0]("first")
    with Session.begin() as db:
        uid = db.scalar(select(Account.id).filter_by(email=cred["email"]))
    with routed(uid) as db:
        drive.put(db, "google", {"test": True})
    version(client)
    data = client.get("/api/resumes/1/pdf").content
    bucket.get_object.return_value["Body"].read.return_value = data
    assert client.post("/api/cloud/1/pdf", json={"confirm_upload": True}).is_success
    key = client.post("/api/links", json={"approve": True, "resume_id": 1}).json()["id"]
    signup[0]("second")
    assert client.get("/api/links").json() == []
    assert not client.get("/api/workspace").json()["settings"]["drive"]
    assert client.post("/api/links/" + key, json={}).status_code == 400
    client.cookies.clear()
    assert client.get("/r/" + key).content == data
    assert client.get("/api/links").status_code == 401


def test_google_login(client, signup, monkeypatch):
    from cryptography.fernet import Fernet
    from google.oauth2 import id_token

    monkeypatch.setattr(settings, "google_client_id", "example")
    monkeypatch.setattr(settings, "google_client_secret", "demo")
    client.cookies.clear()
    assert (
        "code_challenge="
        in client.post("/api/auth/google/start", json={}).json()["url"]
    )
    monkeypatch.setattr(
        id_token,
        "verify_oauth2_token",
        lambda *a: {"email": "test@gmail.com", "email_verified": True},
    )
    client.cookies.set(
        "google_proof", Fernet(settings.token_key).encrypt(b"a" * 30).decode()
    )
    assert client.post("/api/auth/google/finish", json={}).is_success
    assert client.get("/api/auth/me").json()["email"] == "test@gmail.com"
