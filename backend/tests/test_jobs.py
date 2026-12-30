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


def test_expiry(client, monkeypatch):
    monkeypatch.setattr(boards.settings, "job_boards", "lever:example")
    for number in [1, 2]:
        monkeypatch.setattr(
            boards,
            "read_board",
            lambda src, n=number: [{**JOB, "source": src, "url": JOB["url"] + str(n)}],
        )
        assert client.post("/api/search", json={"refresh": True}).json()["fetched"] == 1
    assert client.get("/api/jobs/1").json()["status"] == "expired"
    assert len(client.post("/api/search", json={}).json()["jobs"]) == 1


def test_adzuna_and_sites(client, monkeypatch):
    from unittest.mock import Mock

    from backend.app.integrations import job_sources

    monkeypatch.setattr(boards.settings, "adzuna_id", "example")
    monkeypatch.setattr(boards.settings, "adzuna_key", "example")
    response = Mock()
    response.json.return_value = {
        "results": [
            {
                "title": "Python intern",
                "company": {"display_name": "Example"},
                "location": {"display_name": "Hyderabad"},
                "redirect_url": "https://www.adzuna.in/jobs/details/42",
                "description": "Python internship",
                "created": "2026-01-01",
                "salary_min": 12345,
            }
        ]
    }
    monkeypatch.setattr(job_sources.httpx, "get", lambda *a, **kw: response)
    row = client.post(
        "/api/search", json={"refresh": True, "level": "Internship"}
    ).json()["jobs"][0]
    assert row["source"] == "adzuna" and row["salary"] == "12345"
    for site, source in job_sources.SITES.items():
        assert job_sources.source_for("https://www." + site + "/jobs/42") == source
