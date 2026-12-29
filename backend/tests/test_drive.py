from unittest.mock import MagicMock

from backend.app.db import Vault, transaction
from backend.app.integrations import drive

from .test_resumes import version


def test_drive(client, monkeypatch):
    api = MagicMock()
    monkeypatch.setattr(drive, "service", lambda db: api)
    files = api.files()
    files.list.return_value.execute.return_value = {"files": []}
    files.create.return_value.execute.return_value = {
        "id": "file",
        "webViewLink": "https://drive.google.com/example",
    }
    version(client)
    url = "/api/drive/1/pdf"
    assert client.post(url, json={"confirm_public": True}).status_code == 400
    assert not client.post(url, json={"confirm_upload": True}).json()["public"]
    assert files.create.call_count == 4
    api.permissions.assert_not_called()
    assert client.post(
        url, json={"confirm_upload": True, "confirm_public": True}
    ).json()["public"]
    api.permissions().create.assert_called_once()
    assert files.create.call_count == 4


def test_vault():
    with transaction() as db:
        drive.put(db, "example", {"data": "sensitive"})
        assert "sensitive" not in db.get(Vault, "example").value
        assert drive.read(db, "example")["data"] == "sensitive"


def test_oauth_state_and_pkce(client, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    monkeypatch.setattr(
        drive.settings, "google_client_id", "client.apps.googleusercontent.com"
    )
    monkeypatch.setattr(drive.settings, "google_client_secret", "test-only")
    result = client.post("/api/google/start", json={}).json()
    params = parse_qs(urlsplit(result["url"]).query)
    assert params["code_challenge_method"] == ["S256"]
    assert params["scope"] == [drive.SCOPE]
    assert (
        client.get("/api/google/callback?state=wrong&code=invalid").status_code == 400
    )
