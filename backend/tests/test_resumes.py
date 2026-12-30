import io

import pymupdf
from docx import Document

from backend.app.services import resumes

from .test_jobs import JOB


def version(client):
    client.put(
        "/api/profile",
        json={
            "name": "Test User",
            "skills": "React, Python",
            "projects": "Built chatbot",
        },
    )
    jid = client.post("/api/jobs", json=JOB).json()["id"]
    return client.post(f"/api/jobs/{jid}/resumes").json()


def test_outputs(client, monkeypatch):
    assert version(client)["version"] == 1
    monkeypatch.setattr(
        resumes, "rank", lambda *_: {"skills": [1, -1, 300], "projects": []}
    )
    row = version(client)
    assert row["version"] == 2
    data = client.get("/api/resumes/2/pdf").content
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        assert "Python, React" in pdf[0].get_text() and "Java" not in pdf[0].get_text()
    doc = Document(io.BytesIO(client.get("/api/resumes/1/docx").content))
    assert "Built chatbot" in [p.text for p in doc.paragraphs]


def test_projects_preserve_evidence():
    from backend.app.services.parsing import parse

    source = "Test User\nProjects\n" + "\n\n".join(
        ["Portfolio", "Game", "Blog", "Planner", "Python parser\nRead 20 files"]
    )
    profile = parse(source).model_dump()
    snapshot = resumes.tailor(profile, {**JOB, "skills": ["Python"]})
    projects = snapshot["sections"]["projects"]
    assert projects.startswith("Python parser\nRead 20 files")
    assert len(projects.split("\n\n")) == 4


def test_resume_coverage(client):
    first = version(client)
    assert first["ats"]["matched"] == ["Python"]
    assert "Java" in first["ats"]["missing"]
    assert version(client)["changed"] == []
    match = client.get("/api/jobs/1").json()["match"]
    assert len(match["breakdown"]) == 6 and match["learning_plan"]
