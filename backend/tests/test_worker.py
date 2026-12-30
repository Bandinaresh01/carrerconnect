from backend.app import worker
from backend.app.db import Record, transaction


def test_dispatch(client, monkeypatch):
    calls = []
    monkeypatch.setattr(worker.run, "apply_async", lambda **kw: calls.append(kw))
    with transaction() as db:
        worker.submit(db, "search", {"refresh": False}, "a")
    assert len(calls) == 1
    worker.run("owner", "a")
    worker.run("owner", "a")
    with transaction() as db:
        assert db.get(Record, "a").data["status"] == "complete"


def test_worker_resume(client, monkeypatch):
    from backend.app.config import settings

    from .test_parsing import doc

    monkeypatch.setattr(settings, "redis_url", "redis://localhost")
    calls = []
    monkeypatch.setattr(worker.run, "apply_async", lambda **kw: calls.append(kw))
    result = client.post("/api/master", files={"file": ("resume.docx", doc())})
    key = result.json()["task"]
    assert calls[0]["args"] == ["owner", key]
    worker.run("owner", key)
    assert client.get("/api/tasks/" + key).json()["status"] == "complete"
    assert client.get("/api/profile").json()["profile"]["name"] == "Test User"


def test_account_mail_worker(client, monkeypatch):
    from backend.app import auth
    from backend.app.config import settings

    monkeypatch.setattr(settings, "redis_url", "redis://localhost")
    deliveries = []
    monkeypatch.setattr(auth, "mail", lambda *args: deliveries.append(args))
    monkeypatch.setattr(
        worker.deliver_account_mail, "delay", worker.deliver_account_mail.run
    )
    assert client.post(
        "/api/auth/start/register",
        json={"email": "new@example.org", "password": "a testing password"},
    ).is_success
    assert len(deliveries) == 1
    assert client.post(
        "/api/auth/finish/verify", json={"token": deliveries[0][2]}
    ).is_success


def test_daily_reminders_are_idempotent(client, monkeypatch):
    from datetime import UTC, datetime

    from backend.app.db import record, records
    from backend.app.integrations import gmail

    from .test_jobs import JOB

    def unavailable(_):
        raise ValueError("offline")

    monkeypatch.setattr(gmail, "ingest", unavailable)
    client.post("/api/jobs", json=JOB)
    client.post(
        "/api/tracker",
        json={
            "job_id": 1,
            "status": "Applied",
            "follow_up": datetime.now(UTC).date().isoformat(),
        },
    )
    with transaction() as db:
        record(
            db,
            "preferences",
            {"enabled": True, "hour": 8, "alerts": True, "reminders": True},
            "preferences",
        )
        for _ in range(2):
            worker.execute(db, "daily", [])
        items = records(db, "notification")
        assert len(items) == 2
        assert any("Follow up with Example" in r["text"] for r in items)
