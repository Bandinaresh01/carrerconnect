import pytest

from backend.app.services.referrals import compose

from .test_contacts import CSV
from .test_resumes import version


def test_message():
    for n in range(1, 130):
        result = compose(
            "Priya", "Engineer" + "x" * n, "Example", "https://example.com/" + "x" * 40
        )
        assert result["length"] == len(result["message"]) <= 200
    assert compose("P", "Role", "Company", "https://example.org")["includes_link"]
    with pytest.raises(ValueError):
        compose("P", "x" * 190, "y" * 180)


def test_journey(client):
    version(client)
    client.post("/api/contacts", files={"file": ("Connections.csv", CSV)})
    result = client.post(
        "/api/referrals", json=dict(job_id=1, contact_id=1, resume_id=1)
    ).json()
    assert "Priya" in result["message"] and "Example" in result["message"]
    assert (
        client.post(
            "/api/tracker", json=dict(job_id=1, resume_id=1, status="Applied")
        ).status_code
        == 200
    )
    assert client.get("/api/workspace").json()["history"][0]["status"] == "Applied"
