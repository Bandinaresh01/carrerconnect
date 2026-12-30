"""Optional preview only. No owner database, email, Drive, or hosted model access."""

import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from threading import Lock

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from .db import Base, Contact, Event, Job, Resume
from .schemas import candidate
from .services.contacts import company_key
from .services.jobs import Listing, store
from .services.parsing import Profile
from .services.resumes import tailor

SAMPLES = [
    ("Google", "Software Engineer, University Graduate", "Bengaluru", 16),
    ("Microsoft", "Software Engineer", "Hyderabad", 11),
    ("Amazon", "Software Development Engineer I", "Bengaluru", 8),
    ("Atlassian", "Backend Developer", "Remote, India", 6),
    ("Adobe", "Machine Learning Engineer", "Noida, India", 5),
    ("Flipkart", "Python Developer", "Bengaluru", 4),
    ("Razorpay", "Backend Engineer", "Bengaluru", 4),
    ("Swiggy", "Data Analyst", "Hyderabad", 3),
]
COMPANIES = [
    "Oracle",
    "Stripe",
    "Cisco",
    "Nvidia",
    "Salesforce",
    "Paytm",
    "IBM",
    "Wipro",
    "Zoho",
    "Uber",
    "Intuit",
    "Infosys",
    "Freshworks",
    "ServiceNow",
    "Deloitte",
    "SAP",
]


def seed(db):
    row = candidate(db)
    skills = "Python, Java, SQL, JavaScript, Git, Linux, REST, FastAPI, AWS, HTML, Docker, React, NumPy, Flask, Pandas, Django"
    row.profile = Profile(
        name="Aarav Sharma",
        contact="aarav@example.org",
        education="B.Tech Artificial Intelligence and Machine Learning",
        skills=skills,
        projects="Built a Python and SQL job tracker.\n\nTrained an image classifier using NumPy.",
        experience="Backend development intern",
        certifications="Cloud fundamentals",
        summary="Entry-level developer interested in AI and backend systems.",
    ).model_dump()
    row.preferences = {
        **row.preferences,
        "roles": row.preferences["roles"]
        + [
            "Software Development Engineer",
            "Machine Learning Engineer",
            "Backend Engineer",
        ],
    }
    for i, (name, company, title) in enumerate(
        [
            ("Priya Mehta", "Google", "Software Engineer"),
            ("Rahul Verma", "Microsoft", "Senior Developer"),
            ("Sneha Reddy", "Amazon", "SDE II"),
            ("Vikram Patel", "Atlassian", "Backend Engineer"),
            ("Ananya Iyer", "Adobe", "ML Engineer"),
            ("Kabir Shah", "Flipkart", "Engineer"),
        ]
    ):
        db.add(
            Contact(
                url=f"https://www.linkedin.com/in/example-sample-{i}",
                company=company_key(company),
                info=dict(
                    name=name,
                    position=title,
                    company=company,
                    connected="12 Mar 2025",
                    email="",
                    sample=True,
                ),
            )
        )

    def stamp(hours):
        return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()

    for i, (company, title, location, num) in enumerate(
        SAMPLES
        + [
            (
                c,
                [
                    "Python Developer",
                    "Backend Developer",
                    "DevOps Engineer",
                    "AI/ML Engineer",
                ][i % 4],
                ["Pune, India", "Hyderabad", "Bengaluru"][i % 3],
                3 if i < 8 else 2,
            )
            for i, c in enumerate(COMPANIES)
        ]
    ):
        required = skills.split(", ")[: num - 1] + ["Kubernetes"]
        if i >= 16:
            required += ["Redis", "Spark", "Kafka"]
        desc = (
            f"Sample opportunity for a {title} at {company}. Join the engineering team to build services, test new features and collaborate on code reviews. This illustrative listing is for exploring the workflow only.\n\nRequirements\n"
            + ", ".join(required)
        )
        data = Listing(
            company=company,
            title=title,
            location=location,
            experience="Entry level",
            skills=required,
            description=desc,
            source="Sample",
            posted=stamp(i * 10 + 2)[:10],
        )
        job = db.get(Job, store(db, data)["id"])
        job.created = stamp(
            [
                2,
                4,
                6,
                9,
                15,
                19,
                22,
                27,
                30,
                35,
                43,
                46,
                53,
                60,
                65,
                67,
                75,
                76,
                89,
                95,
                99,
                101,
                120,
                145,
            ][i]
        )
        if i in (1, 5, 7):
            job.saved = True
        if i >= 8:
            job.saved = True
            status = (
                ["Applied"] * 7
                + ["Interview"] * 3
                + ["Offer"]
                + ["Rejected"] * 2
                + ["Saved"] * 3
            )[i - 8]
            cv = None
            if i < 14:
                sample = Resume(
                    job_id=job.id,
                    version=1,
                    snapshot=tailor(row.profile, job.data),
                    pdf=b"",
                    docx=b"",
                )
                db.add(sample)
                db.flush()
                cv = sample.id
                db.get(Resume, cv).created = stamp(6 + (i - 8) * 17)
            db.add(
                Event(job_id=job.id, resume_id=cv, status=status, created=stamp(i * 3))
            )


@lru_cache(maxsize=16)
def instance(key):
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)
    with sessions.begin() as db:
        seed(db)
    return sessions, Lock()


def install_demo(app, authorize, session):
    from fastapi import HTTPException, Request, Response

    from .config import settings

    if (
        settings.ai_provider != "local"
        or settings.imap_host
        or settings.adzuna_key
        or settings.redis_url
        or settings.google_client_id
    ):
        raise RuntimeError("Run previews separately without integration credentials")

    def sandbox(req: Request, response: Response):
        key = req.cookies.get("sample")
        if not key:
            if req.url.path != "/api/workspace":
                raise HTTPException(401)
            key = secrets.token_urlsafe(32)
            response.set_cookie(
                "sample",
                key,
                httponly=True,
                samesite="lax",
                secure=settings.base_url.startswith("https://"),
            )
        factory, lock = instance(key)
        with lock, factory.begin() as db:
            yield db

    def check(req: Request):
        if req.url.path.startswith(("/api/google", "/api/drive", "/api/login")):
            raise HTTPException(403, "Disabled in sample mode")

    app.dependency_overrides[authorize] = check
    app.dependency_overrides[session] = sandbox
