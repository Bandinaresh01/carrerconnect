def test_preferences(client):
    p = client.get("/api/profile").json()["preferences"]
    assert "Hyderabad" in p["locations"]
    assert client.put("/api/preferences", json={"roles": []}).status_code == 422
    assert (
        client.put("/api/preferences", json={**p, "locations": ["Chennai"]}).status_code
        == 200
    )
    assert client.get("/api/profile").json()["preferences"]["locations"] == ["Chennai"]
    client.headers.clear()
    assert client.get("/api/profile").status_code == 401


def test_cookie_and_request_guard(client):
    assert client.post("/api/login", json={}).status_code == 200
    assert client.cookies.get("owner") not in client.headers["authorization"]
    del client.headers["authorization"]
    assert client.get("/api/profile").status_code == 200
    assert client.post("/api/logout", json={}).status_code == 200
    assert client.get("/api/profile").status_code == 401
    client.headers.clear()
    assert client.post("/api/login", json={}).status_code == 403


def test_scanner_and_origin(client, monkeypatch, tmp_path):
    from backend.app.config import settings

    monkeypatch.setattr(settings, "clamd_socket", str(tmp_path / "missing"))
    r = client.post("/api/master", files={"file": ("resume.pdf", b"%PDF-123")})
    assert r.status_code == 400 and "scanner" in r.json()["detail"]
    monkeypatch.setattr(settings, "production", True)
    assert (
        client.post(
            "/api/login", headers={"Origin": "https://other.example.org"}, json={}
        ).status_code
        == 403
    )
    assert "strict-transport-security" in client.get("/ready").headers


def test_login_limit(client):
    import pytest
    from fastapi import HTTPException

    from backend.app.auth import limit

    limit("test", 1)
    with pytest.raises(HTTPException) as exc:
        limit("test", 1)
    assert exc.value.status_code == 429


def test_secret_source(monkeypatch, tmp_path):
    import secrets

    import pytest
    from cryptography.fernet import Fernet

    from backend.app.config import load_settings

    monkeypatch.delenv("CC_SECRET_ID", raising=False)
    monkeypatch.delenv("CC_SECRETS_DIR", raising=False)
    for k, v in {
        "PRODUCTION": "true",
        "BASE_URL": "https://careers.example.org",
        "MAIL_FROM": "from@example.org",
        "SMTP_HOST": "smtp.example.org",
        "DATABASE_URL": "postgresql+psycopg://test@postgres/database",
        "REDIS_URL": "redis://broker",
    }.items():
        monkeypatch.setenv(k, v)
    with pytest.raises(ValueError, match="managed secret"):
        load_settings()
    monkeypatch.setenv("CC_SECRETS_DIR", str(tmp_path))
    for k, v in {
        "app_token": secrets.token_urlsafe(),
        "mcp_token": secrets.token_urlsafe(),
        "token_key": Fernet.generate_key().decode(),
        "database_url": "postgresql+psycopg://test@postgres/database",
        "redis_url": "redis://broker",
    }.items():
        (tmp_path / k).write_text(v)
    assert load_settings().production
