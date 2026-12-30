import io
import re
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Inches, Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate
from sqlalchemy import func, select

from ..config import settings
from ..db import Job, Resume, require
from ..integrations.ranking import rank
from ..schemas import candidate
from .matching import contains

FONT = Path("/usr/share/fonts/truetype/dejavu")
if (FONT / "DejaVuSans.ttf").exists():
    for name in ["DejaVuSans", "DejaVuSans-Bold"]:
        pdfmetrics.registerFont(TTFont(name, str(FONT / (name + ".ttf"))))
else:
    FONT = None


def tailor(profile, job):
    if not profile.get("name") or not any(
        profile.get(k) for k in ("experience", "education", "skills", "projects")
    ):
        raise ValueError("Upload or complete your profile before tailoring")
    data = profile.copy()
    groups = {
        "skills": re.split(r"[,;\n]", profile.get("skills", "")),
        "projects": re.split(r"\n\s*\n", profile.get("projects", "")),
    }
    groups = {k: [s.strip() for s in items if s.strip()] for k, items in groups.items()}
    ranking = rank(groups, job["description"])
    for key, values in groups.items():

        def relevance(i, values=values):
            return sum(contains(values[i], s) for s in job["skills"])

        ordered = sorted(range(len(values)), key=relevance, reverse=True)
        if ranking:
            indices = [i for i in ranking[key] if 0 <= i < len(values)]
            ordered = list(dict.fromkeys(indices + ordered))
        # Keep all short lists. For long profiles, select whole entries with relevant evidence.
        cap = 18 if key == "skills" else 4
        if len(ordered) > cap:
            selected = [i for i in ordered if relevance(i) > 0]
            ordered = (selected + [i for i in ordered if i not in selected])[:cap]
        separator = ", " if key == "skills" else "\n\n"
        data[key] = separator.join(values[i] for i in ordered)
    body = "\n".join(data.values())
    present = [k for k in job["skills"] if contains(body, k)]
    data["target"] = job["title"] + " at " + job["company"]
    return {
        "sections": data,
        "ats": {
            "matched": present,
            "missing": [k for k in job["skills"] if k not in present],
            "coverage": round(len(present) * 100 / max(1, len(job["skills"]))),
        },
        "provider": settings.ai_provider if ranking else "local",
        "keywords": job["skills"],
    }


def render(sections):
    document = Document()
    page = document.sections[0]
    page.left_margin = page.right_margin = Inches(0.8)
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    elements = []

    def line(text, size=10, bold=False):
        p = document.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = bold
        run = p.add_run(text)
        run.bold = bold
        run.font.size = Pt(size + 1)
        family = "DejaVuSans" if FONT else "Helvetica"
        style = ParagraphStyle(
            "Resume",
            fontName=family + ("-Bold" if bold else ""),
            fontSize=size,
            leading=size * 1.4,
            spaceAfter=4,
            keepWithNext=bold,
        )
        elements.append(Paragraph(escape(text), style))

    line(sections["name"], 19, True)
    for s in sections["contact"].splitlines():
        line(s)
    line("Target role: " + sections["target"], 11)
    for key in (
        "summary",
        "skills",
        "experience",
        "projects",
        "education",
        "certifications",
        "achievements",
    ):
        if sections.get(key):
            line(key.upper(), 12, True)
            for s in sections[key].splitlines():
                if s.strip():
                    line(s)
    pdf, docx = io.BytesIO(), io.BytesIO()
    SimpleDocTemplate(
        pdf, pagesize=A4, leftMargin=50, rightMargin=50, topMargin=48, bottomMargin=48
    ).build(elements)
    document.save(docx)
    return pdf.getvalue(), docx.getvalue()


def metadata(row):
    return dict(
        id=row.id,
        job_id=row.job_id,
        version=row.version,
        created=row.created,
        drive=row.drive,
        **row.snapshot,
    )


def generate(db, job_id):
    job = require(db, Job, job_id)
    snapshot = tailor(candidate(db).profile, job.data)
    previous = db.scalar(
        select(Resume).filter_by(job_id=job_id).order_by(Resume.version.desc())
    )
    before = previous.snapshot["sections"] if previous else candidate(db).profile
    snapshot["changed"] = [
        k for k, v in snapshot["sections"].items() if before.get(k) != v
    ]
    pdf, docx = render(snapshot["sections"])
    version = (
        db.scalar(select(func.max(Resume.version)).where(Resume.job_id == job_id)) or 0
    ) + 1
    row = Resume(job_id=job_id, version=version, pdf=pdf, docx=docx, snapshot=snapshot)
    db.add(row)
    db.flush()
    return metadata(row)


TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
