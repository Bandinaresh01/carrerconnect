import os
import secrets

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

os.environ.update(
    DATABASE_URL="sqlite://",
    APP_TOKEN=secrets.token_urlsafe(),
    MCP_TOKEN=secrets.token_urlsafe(),
    TOKEN_KEY=Fernet.generate_key().decode(),
    BASE_URL="http://localhost:3000",
    MCP_ISSUER="",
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
def isolated():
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
