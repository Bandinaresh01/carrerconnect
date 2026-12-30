"""Line-preserving extraction. A user can correct sections without editing the original."""

import io
import re
import zipfile
from pathlib import Path

import pymupdf
from docx import Document
from docx.table import Table
from pydantic import Field

from ..config import LIMIT
from ..schemas import Input, candidate


class Profile(Input):
    name: str = Field(default="", max_length=180)
    contact: str = ""
    education: str = ""
    skills: str = ""
    experience: str = ""
    projects: str = ""
    certifications: str = ""
    achievements: str = ""
    summary: str = ""


HEADINGS = {
    "education": "education|educational qualifications?|academic background|academics",
    "skills": "(?:technical |key |core |professional )?skills(?: & tools)?|technologies|tech stack|competencies",
    "experience": "(?:(?:work|relevant|professional|industry|internship) )?experience(?: and internships)?|internships?|employment history",
    "projects": "(?:(?:academic|key|selected|personal|technical) )?projects?",
    "certifications": "certifications?|courses|licenses and certifications|certificates",
    "achievements": "achievements?|awards(?: and achievements)?|honors",
    "summary": "(?:professional |career |profile )?(?:summary|objective)|about me|profile",
    "contact": "contact(?: information)?|personal details",
}


def extract(filename, content):
    ext = Path(filename).suffix.lower()
    if not content or len(content) > LIMIT:
        raise ValueError("Choose a non-empty PDF or DOCX up to 5 MiB")
    from ..scanning import scan

    scan(content)
    try:
        if ext == ".pdf" and content.startswith(b"%PDF-"):
            with pymupdf.open(stream=content, filetype="pdf") as pdf:
                if pdf.is_encrypted or len(pdf) > 20:
                    raise RuntimeError
                return "\n".join(p.get_text(sort=True) for p in pdf)
        if ext == ".docx" and content.startswith(b"PK"):
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                if (
                    len(z.infolist()) > 1000
                    or sum(i.file_size for i in z.infolist()) > 25000000
                ):
                    raise RuntimeError
                if any(i.lower().endswith("vbaproject.bin") for i in z.namelist()):
                    raise RuntimeError
            doc = Document(io.BytesIO(content))
            lines = []
            for block in doc.iter_inner_content():
                if isinstance(block, Table):
                    lines.extend(c.text for r in block.rows for c in r.cells)
                else:
                    lines.append(block.text)
            return "\n".join(lines)
    except Exception:
        raise ValueError(
            "Unreadable or protected resume. Use a text PDF (up to 20 pages) or DOCX."
        ) from None
    raise ValueError("File type does not match PDF or DOCX")


def parse(text):
    lines = [s.strip() for s in text.strip().splitlines()]
    if sum(bool(line) for line in lines) < 2 or len(text) > 60000:
        raise ValueError(
            "Expected a text resume with a name and sections. Scans need OCR first."
        )
    data = {"name": lines.pop(0)}
    section = "contact"
    separate = False
    for s in lines:
        if not s:
            separate = section == "projects"
            continue
        for key, pattern in HEADINGS.items():
            m = re.fullmatch(r"(?:" + pattern + r")\s*(?::\s*(.*))?", s, re.I)
            if m:
                section = key
                s = m.group(1) or ""
                break
        if s:
            delimiter = "\n\n" if separate and section == "projects" else "\n"
            data[section] = (data.get(section, "") + delimiter + s).strip()
        separate = False
    return Profile(**data)


def save_profile(db, profile):
    if len(profile.model_dump_json()) > 80000:
        raise ValueError("Profile is too long")
    row = candidate(db)
    row.profile = profile.model_dump()
    from .matching import rematch

    rematch(db)
    return row.profile


def upload(db, filename, content):
    p = parse(extract(filename, content))
    row = candidate(db)
    row.filename = Path(filename).name[:240]
    row.master = content
    return save_profile(db, p)
