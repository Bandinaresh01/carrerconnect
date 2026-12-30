from unittest.mock import MagicMock

from backend.app.services import sharing

from .test_resumes import version


def test_link(client, monkeypatch):
    monkeypatch.setattr(sharing.settings, "short_origin", "https://cv.example.org")
    monkeypatch.setattr(sharing.settings, "storage_provider", "s3")
    client_s3 = MagicMock()
    monkeypatch.setattr(sharing, "s3", lambda: client_s3)
    version(client)
    data = client.get("/api/resumes/1/pdf").content
    client_s3.get_object.return_value["Body"].read.return_value = data
    assert client.post("/api/cloud/1/pdf", json={}).status_code == 400
    assert client.post("/api/cloud/1/pdf", json={"confirm_upload": True}).is_success
    assert client.post("/api/links", json={"resume_id": 1}).status_code == 400
    item = client.post("/api/links", json={"resume_id": 1, "approve": True}).json()
    key = item["id"]
    assert client.get("/r/" + key).content == data
    assert client.get("/api/links").json()[0]["hits"] == 1
    assert client.post(
        "/api/links/" + key, json={"days": 4, "approve": True}
    ).is_success
    assert client.post("/api/links/" + key, json={}).is_success
    assert client.get("/r/" + key).status_code == 404


def test_link_in_queue(client, monkeypatch):
    from .test_contacts import CSV

    monkeypatch.setattr(sharing.settings, "short_origin", "https://cv.example.org")
    monkeypatch.setattr(sharing, "read_cloud", lambda *args: b"verified")
    version(client)
    client.post("/api/contacts", files={"file": ("Connections.csv", CSV)})
    link = client.post("/api/links", json={"approve": True, "resume_id": 1}).json()
    req = {
        "resume_id": 1,
        "job_id": 1,
        "contact_id": 1,
        "link_id": link["id"],
        "alternative": True,
    }
    msg = client.post("/api/referrals", json=req).json()
    queued = client.post("/api/queue", json=req).json()
    assert link["url"] in msg["message"] == queued["message"]
    assert msg["length"] == len(msg["message"]) <= 200
    import time

    monkeypatch.setattr(
        sharing, "time", MagicMock(time=lambda: time.time() + 86400 * 15)
    )
    assert client.get("/r/" + link["id"]).status_code == 404
    assert client.post("/api/queue", json=req).status_code == 400
