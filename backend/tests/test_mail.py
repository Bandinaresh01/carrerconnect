import base64
from unittest.mock import MagicMock

from backend.app.integrations import gmail


def test_inbox(client, monkeypatch):
    mail = MagicMock()
    api = mail.users().messages()
    monkeypatch.setattr(gmail, "service", lambda *a: mail)
    api.list.return_value.execute.return_value = {"messages": [{"id": "id"}]}
    content = (
        b'<a href="https://naukri.com/example">Developer at Example | Bengaluru</a>'
    )
    api.get.return_value.execute.return_value = {
        "snippet": "Python intern",
        "payload": {
            "headers": [],
            "mimeType": "text/html",
            "body": {"data": base64.urlsafe_b64encode(content)},
        },
    }
    assert client.post("/api/gmail/sync", json={}).json()["imported"] == 1
    assert client.post("/api/gmail/sync", json={}).json()["imported"] == 0
    assert client.get("/api/workspace").json()["jobs"][0]["source"] == "Naukri"


def test_drafts_only(client, monkeypatch):
    from .test_resumes import version

    version(client)
    mail = MagicMock()
    monkeypatch.setattr(gmail, "service", lambda *a: mail)
    mail.users().drafts().create.return_value.execute.return_value = {"id": "draft"}
    data = {"job_id": 1, "to": "person@example.org", "follow_up": True}
    assert client.post("/api/gmail/draft", json=data).status_code == 400
    assert (
        client.post("/api/gmail/draft", json={**data, "confirm": True}).json()[
            "draft_id"
        ]
        == "draft"
    )
    mail.users().messages().send.assert_not_called()
