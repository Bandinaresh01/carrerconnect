"""Cross-feature tests use isolated test fixtures only."""

from datetime import date, timedelta

import pytest

from backend.app.integrations import boards
from backend.app.services.contacts import company_key
from backend.app.services.intelligence import age, levels
from backend.app.services.referrals import compose

from .test_contacts import CSV
from .test_jobs import JOB


@pytest.mark.parametrize(
    "name", ["Ａ & B, Inc.", "A and B India Pvt. Ltd.", "A_AND_B L.L.C."]
)
def test_company_equivalence(name):
    assert company_key(name) == "a and b"
    assert company_key("A and B Consulting") != company_key(name)


def load_contact(client, body=CSV, expected=1):
    assert (
        client.post("/api/contacts", files={"file": ("Connections.csv", body)}).json()[
            "imported"
        ]
        == expected
    )
    return client.get("/api/contacts").json()[0]


def test_contact_evidence_is_role_specific(client):
    person = load_contact(client)
    assert not person.get("verified_on")
    path = f"/api/contacts/{person['id']}/evidence"
    assert client.put(path, json={"verified_on": "2999-01-01"}).status_code == 400
    details = {"verified_on": "2023-01-03", "years": 7, "domain": "Python"}
    assert client.put(path, json=details).is_success
    assert load_contact(client).items() >= details.items()
    for key in details:
        assert not load_contact(client, CSV.replace(b"Developer", b"Consultant")).get(
            key
        )


def test_person_order_and_profile_intersection(client):
    assert client.post("/api/jobs", json=JOB).is_success
    rows = ["First Name,Last Name,Company,URL,Position"]
    for i, role in enumerate(
        [
            "Sales recruiter",
            "Sr. Engineer",
            "Technical Lead",
            "Engineering Manager",
            "Technical Recruiter",
            "Python Recruiter",
        ]
    ):
        rows.append(f"Fixture,{i},Example,https://www.linkedin.com/in/test-{i},{role}")
    assert (
        client.post(
            "/api/contacts",
            files={"file": ("Connections.csv", "\n".join(rows).encode())},
        ).json()["imported"]
        == 6
    )
    path = "/api/contacts?job_id=1"
    before = client.get(path).json()
    assert client.put("/api/profile", json={"skills": "Python"}).is_success
    people = client.get(path).json()
    assert [p["id"] for p in people] == [6, 5, 4, 3, 2, 1]
    assert people[0]["shared"] == ["Python"]
    assert people[0]["score"] > before[0]["score"]
    assert all(sum(p["points"].values()) == p["score"] for p in people)
    assert all(p["points"]["experience"] == 0 for p in people)


def test_discovery_expiry_and_freshness(client, monkeypatch):
    assert age("") is None and age("not supplied") is None
    assert age((date.today() + timedelta(days=5)).isoformat()) is None
    assert levels({**JOB, "description": "Fresher"}) == dict(fresher=True, early=True)
    assert not levels({**JOB, "description": "2+ years"})["fresher"]
    assert not levels(JOB)["early"]
    assert client.put("/api/profile", json={"skills": "Python SQL Java"}).is_success
    monkeypatch.setattr(boards.settings, "job_boards", "lever:example")
    listings = [
        {**JOB, "source": "lever:example"},
        {
            **JOB,
            "source": "lever:example",
            "title": "Analyst",
            "url": JOB["url"] + "4",
            "description": "Excel required",
            "posted": date.today().isoformat(),
        },
    ]
    monkeypatch.setattr(boards, "read_board", lambda src: listings)

    def refresh():
        assert client.post("/api/search", json={"refresh": True}).is_success
        return client.get("/api/linkedin/discovery").json()

    result = refresh()
    assert [j["days"] for j in result] == [None, 0]
    listings.pop(0)
    assert refresh() == result[1:]
    assert any(
        j["status"] == "expired" for j in client.get("/api/workspace").json()["jobs"]
    )


def start(client):
    assert client.post("/api/jobs", json=JOB).is_success
    load_contact(client)
    return client.post(
        "/api/queue/drafts", json={"job_id": 1, "contact_ids": [1]}
    ).json()[0]


def test_atomic_batch_and_individual_approval(client):
    item = start(client)
    assert item["state"] == "Draft"
    assert (
        client.post(
            "/api/queue/drafts", json={"job_id": 1, "contact_ids": [1, 9876543]}
        ).status_code
        == 400
    )
    assert len(client.get("/api/workspace").json()["queue"]) == 1
    path = "/api/queue/" + item["record_id"]
    assert client.post(path + "/sent", json={}).status_code == 400

    def move(state, confirmed=True, **extra):
        return client.post(
            path + "/transition", json={"state": state, "confirmed": confirmed, **extra}
        )

    assert move("Ready", False, message="Hello").status_code == 400
    assert move("Ready", message="😊" * 201).status_code == 422
    assert move("Ready", message="😊" * 200).json()["length"] == 200
    assert move("Accepted").status_code == 400
    assert move("Opened", False).is_success
    assert move("Sent", False).status_code == 400
    assert move("Sent").is_success
    result = move("Declined").json()
    assert [h["state"] for h in result["history"]] == [
        "Draft",
        "Ready",
        "Opened",
        "Sent",
        "Declined",
    ]
    assert move("Accepted").status_code == 400
    for _ in range(2):
        assert client.post(
            "/api/tracker", json={"job_id": 1, "status": "Applied"}
        ).is_success
    row = client.get("/api/linkedin/companies").json()[0]
    assert row["confirmed"] == row["employees"] == row["applications"] == 1
    assert row["drafts"] == 0 and row["jobs"] == [1]


def test_isolation_even_with_matching_local_ids(client, signup):
    create, _ = signup
    create("owner-one")
    item = start(client)
    create("owner-two")
    assert client.get("/api/linkedin/companies").json() == []
    assert client.get("/api/linkedin/discovery").json() == []
    assert client.put("/api/contacts/1/evidence", json={"years": 4}).status_code == 400
    second = start(client)
    assert item["record_id"] != second["record_id"]
    assert (
        client.post(
            "/api/queue/" + item["record_id"] + "/transition",
            json={"state": "Ready", "confirmed": True, "message": "Hi"},
        ).status_code
        == 400
    )
    queue = client.get("/api/workspace").json()["queue"]
    assert [q["record_id"] for q in queue] == [second["record_id"]]


def test_compaction_and_fallback():
    link = "https://example.com/r/abc"
    long = compose("Alex", "X" * 115, "Example", link, "Python")
    assert long["includes_link"] and long["length"] <= 200
    assert not compose("Alex", "X" * 115, "Example", link + "x" * 50)["includes_link"]
    assert compose(
        "Alex", "Engineer", "Example", skill="Python", alternative=True
    ) != compose("Alex", "Engineer", "Example", skill="Python")


def test_ollama_reranks_only_existing_evidence_once(client, monkeypatch):
    from backend.app.services import referrals

    assert client.put("/api/profile", json={"skills": "Python, SQL"}).is_success
    assert client.post("/api/jobs", json=JOB).is_success
    load_contact(
        client,
        CSV.replace(
            b"Fake,User,https://www.linkedin.com.evil",
            b"Test,Second,https://www.linkedin.com",
        ),
        expected=2,
    )
    calls = []

    def model(inputs, description):
        calls.append((inputs, description))
        return {"skills": [999, -1, 1], "projects": []}

    monkeypatch.setattr(referrals.settings, "ai_provider", "ollama")
    monkeypatch.setattr(referrals.ranking, "rank", model)
    result = client.post(
        "/api/queue/drafts", json={"job_id": 1, "contact_ids": [1, 2]}
    ).json()
    assert calls == [
        ({"skills": ["Python", "SQL"], "projects": []}, JOB["description"])
    ]
    assert len(result) == 2 and all("SQL" in item["message"] for item in result)


def test_unavailable_link_must_be_removed_before_approval(client, monkeypatch):
    from backend.app.services import sharing

    from .test_resumes import version

    monkeypatch.setattr(sharing.settings, "short_origin", "https://cv.example.org")
    monkeypatch.setattr(sharing, "read_cloud", lambda *_: b"verified")
    version(client)
    load_contact(client)
    link = client.post("/api/links", json={"approve": True, "resume_id": 1}).json()
    item = client.post(
        "/api/queue/drafts", json={"job_id": 1, "contact_ids": [1]}
    ).json()[0]
    assert link["url"] in item["message"]
    assert client.post("/api/links/" + link["id"], json={}).is_success
    path = "/api/queue/" + item["record_id"] + "/transition"
    data = {"state": "Ready", "confirmed": True, "message": item["message"]}
    assert client.post(path, json=data).status_code == 400
    data["message"] = "Hello, could we discuss the developer role?"
    assert not client.post(path, json=data).json()["link"]
