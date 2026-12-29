import io

from docx import Document
from reportlab.pdfgen.canvas import Canvas

from backend.app.services.parsing import extract, parse


def doc():
    f = io.BytesIO()
    d = Document()
    for s in [
        "Test User",
        "test@example.org",
        "Technical Skills: Python, SQL",
        "Projects",
        "Python chatbot",
        "Internships",
        "Summer intern",
        "Education",
        "B.Tech",
    ]:
        d.add_paragraph(s)
    d.save(f)
    return f.getvalue()


def test_upload(client):
    for name, data in [
        ("file.txt", doc()),
        ("test.pdf", b"abc"),
        ("test.docx", b"PKbad"),
    ]:
        assert (
            client.post("/api/master", files={"file": (name, data)}).status_code == 400
        )
    p = client.post("/api/master", files={"file": ("cv.docx", doc())}).json()
    assert p["skills"] == "Python, SQL" and p["experience"] == "Summer intern"
    assert client.get("/api/profile").json()["profile"] == p


def test_pdf():
    f = io.BytesIO()
    c = Canvas(f)
    c.drawString(80, 700, "Candidate")
    c.drawString(80, 650, "Achievements: Won debate")
    c.save()
    assert parse(extract("cv.pdf", f.getvalue())).achievements == "Won debate"
