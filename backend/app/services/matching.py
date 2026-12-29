"""Explainable scoring. No generative model can add qualifications."""

import re

from sqlalchemy import select

from ..db import Job
from ..schemas import candidate

SKILLS = "Python|Java|JavaScript|TypeScript|C++|C#|Go|Ruby|Rust|PHP|Scala|Kotlin|Swift|HTML|CSS|React|Angular|Vue|Node.js|Express|Django|Flask|FastAPI|Spring Boot|SQL|MySQL|PostgreSQL|MongoDB|Redis|Kafka|GraphQL|REST|Git|Linux|AWS|Azure|GCP|Docker|Kubernetes|CI/CD|Terraform|Pandas|NumPy|Spark|TensorFlow|PyTorch|scikit-learn|Machine Learning|Deep Learning|AI|GenAI|NLP|Computer Vision|LLM|RAG|LangChain|Hugging Face|OpenAI|Data Structures|Algorithms|Microservices|Power BI|Tableau|Excel|Selenium|Jenkins|Figma".split(
    "|"
)
ALIASES = {
    "PostgreSQL": ["postgres"],
    "Machine Learning": ["ml"],
    "GenAI": ["generative ai"],
    "AI": ["artificial intelligence"],
    "REST": ["restful"],
    "LLM": ["llms", "large language models"],
    "Node.js": ["nodejs"],
    "scikit-learn": ["sklearn"],
    "Go": ["golang"],
}


def contains(text, skill):
    return any(
        re.search(r"(?<![\w+#])" + re.escape(x) + r"(?![\w+#])", text, re.I)
        for x in [skill, *ALIASES.get(skill, [])]
    )


def keywords(text):
    return [s for s in SKILLS if contains(text, s)]


def years(text):
    m = re.search(
        r"\b(\d{1,2})\s*(?:\+|[-–]\s*\d{1,2})?\s*(?:years?|yrs?)\b", text, re.I
    )
    return int(m[1]) if m else None


def analyze(data, p, prefs):
    evidence = "\n".join(
        p.get(s, "")
        for s in ("skills", "experience", "projects", "certifications", "summary")
    )
    skills = data["skills"]
    matched = [s for s in skills if contains(evidence, s)]
    missing = [s for s in skills if s not in matched]
    projects = [
        line
        for line in p.get("projects", "").splitlines()
        if any(contains(line, s) for s in matched)
    ]
    exp = data["experience"]
    need = years(exp)
    gap = ""
    if need and (years(p.get("experience", "")) or 0) < need:
        gap = f"{need}+ years requested. Duration is unverified in your experience."
    elif (
        re.search(r"senior|lead|principal|staff|\bIII\b|\bIV\b", data["title"], re.I)
        and "fresher" in prefs["experience"].lower()
    ):
        gap = "Seniority exceeds the entry-level preference."

    def words(t):
        return set(re.findall("[a-z0-9]+", t.lower())) - {
            "engineer",
            "developer",
            "junior",
            "associate",
        }

    role = any(
        r.lower() in data["title"].lower() or words(r) & words(data["title"])
        for r in prefs["roles"]
    )
    loc = any(
        location.casefold() in data["location"].casefold()
        for location in prefs["locations"]
    )
    parts = {
        "skills": round(65 * len(matched) / max(1, len(skills))),
        "role": 15 * int(role),
        "location": 10 * int(loc),
        "experience": 0 if gap else 10 if exp and exp != "Not listed" else 5,
    }
    score = sum(parts.values())
    reason = (
        f"{len(matched)} of {len(skills)} listed skills appear in your profile. "
        if skills
        else "No recognized skills. Review the job description. "
    )
    reason += gap or (
        "Review the missing skills before applying."
        if missing
        else "Check the full requirements before applying."
    )
    return dict(
        score=score,
        matching=matched,
        missing=missing,
        projects=projects,
        experience_gap=gap,
        reason=reason,
        breakdown=parts,
    )


def rematch(db):
    row = candidate(db)
    for job in db.scalars(select(Job)):
        job.match = (
            analyze(job.data, row.profile, row.preferences) if row.profile else {}
        )
