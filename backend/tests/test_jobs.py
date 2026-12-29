from backend.app.integrations import boards

JOB = dict(
    company="Example",
    title="Python Developer",
    description="Python SQL and Java. Minimum 3 years",
    location="Hyderabad",
    url="https://jobs.lever.co/example/123",
)


def test_jobs(client, monkeypatch):
    monkeypatch.setattr(boards, "read_board", lambda s: [JOB])
    for _ in range(2):
        assert client.post("/api/search", json={"url": JOB["url"]}).status_code == 200
    client.put(
        "/api/profile",
        json={"skills": "Python JavaScript", "projects": "Python chatbot"},
    )
    rows = client.post(
        "/api/search", json={"query": "Python", "location": "Hyderabad"}
    ).json()["jobs"]
    assert len(rows) == 1
    m = rows[0]["match"]
    assert (
        m["projects"]
        and m["experience_gap"]
        and m["matching"] == ["Python"]
        and "Java" in m["missing"]
    )
    assert 0 < m["score"] < 100
    assert (
        client.post(
            "/api/search", json={"url": "https://www.linkedin.com/jobs"}
        ).status_code
        == 400
    )


def test_entry_priority(client, monkeypatch):
    monkeypatch.setattr(boards.settings, "job_boards", "greenhouse:example")
    monkeypatch.setattr(
        boards,
        "read_board",
        lambda s: [
            {**JOB, "title": "Senior Engineer"},
            {
                **JOB,
                "url": JOB["url"] + "4",
                "title": "Junior Python Developer",
                "description": "Entry level",
            },
        ],
    )
    result = client.post("/api/search", json={"refresh": True, "limit": 1}).json()
    assert result["jobs"][0]["title"].startswith("Junior")


def test_mail_import(client, monkeypatch):
    from unittest.mock import MagicMock

    inbox = MagicMock()
    inbox.select.return_value = ("OK", [])
    inbox.search.return_value = ("OK", [b"42"])
    inbox.fetch.return_value = (
        "OK",
        [
            (
                b"42",
                b"Subject: Jobs\r\n\r\nhttps://jobs.lever.co/example/123 https://www.linkedin.com/jobs/123",
            )
        ],
    )
    monkeypatch.setattr(
        boards.imaplib,
        "IMAP4_SSL",
        lambda *a, **kw: MagicMock(__enter__=lambda self: inbox),
    )
    monkeypatch.setattr(boards.settings, "imap_host", "imap.example.org")
    sources = []

    def read(src):
        sources.append(src)
        return [JOB]

    monkeypatch.setattr(boards, "read_board", read)
    assert client.post("/api/search", json={"alerts": True}).json()["fetched"] == 1
    assert sources == ["lever:example"]
    inbox.select.assert_called_once_with(boards.settings.imap_folder, readonly=True)
