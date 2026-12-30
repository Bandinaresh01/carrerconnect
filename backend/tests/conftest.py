import os
import secrets

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

for name in ("CC_SECRET_ID", "CC_SECRETS_DIR"):
    os.environ.pop(name, None)
os.environ.update(
    PRODUCTION="false",
    REDIS_URL="",
    SMTP_HOST="",
    REGISTRATION="true",
    CLAMD_SOCKET="",
    ADZUNA_KEY="",
    STORAGE_PROVIDER="drive",
    SHORT_ORIGIN="",
    DATABASE_URL="sqlite://",
    APP_TOKEN=secrets.token_urlsafe(),
    MCP_TOKEN=secrets.token_urlsafe(),
    TOKEN_KEY=Fernet.generate_key().decode(),
    BASE_URL="http://localhost:3000",
    MCP_ISSUER="",
    LINKEDIN_CLIENT_ID="",
    LINKEDIN_CLIENT_SECRET="",
    LINKEDIN_REDIRECT_URI="",
    GOOGLE_CLIENT_ID="",
    GOOGLE_CLIENT_SECRET="",
    AI_PROVIDER="local",
    DEMO="false",
    IMAP_HOST="",
    IMAP_USER="",
    IMAP_PASSWORD="",
    OPENAI_API_KEY="",
    JOB_BOARDS="",
)
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from backend.app.db import Base, Session
from backend.app.main import app


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    from backend.app.config import settings

    monkeypatch.setattr(settings, "tenant_dir", str(tmp_path / "tenants"))
    monkeypatch.setattr(settings, "local_outbox", str(tmp_path / "outbox"))
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    Session.configure(bind=engine)
    yield
    engine.dispose()


@pytest.fixture(scope="session")
def server():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def client(server):
    server.cookies.clear()
    server.headers.clear()
    server.headers.update(
        {"Authorization": "Bearer " + os.environ["APP_TOKEN"], "X-CareerConnect": "1"}
    )
    return server


@pytest.fixture
def signup(client, monkeypatch):
    from backend.app import auth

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
