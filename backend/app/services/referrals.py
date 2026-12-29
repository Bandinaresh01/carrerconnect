from typing import Literal

from pydantic import PositiveInt
from sqlalchemy import select

from ..db import Contact, Event, Job, Resume, require
from ..schemas import Input
from .contacts import company_key


class Referral(Input):
    job_id: PositiveInt
    contact_id: PositiveInt
    resume_id: PositiveInt | None = None


def compose(first, role, company, link="", skill=""):
    intro = f"Hi {first},"
    target = f"{role} at {company}"
    options = [
        f"{intro} I’m interested in the {target} role. Would you be open to referring me? Thank you!",
        f"{intro} could you guide me on a referral for {target}? Thanks!",
        f"{intro} could you refer me for {target}?",
    ]
    if skill:
        options.insert(
            0,
            f"{intro} I’m interested in {target}. My background includes {skill}. Would you be open to a referral? Thanks!",
        )
    for tail in [f" Resume: {link}", ""] if link else [""]:
        for template in options:
            msg = template + tail
            if len(msg) <= 200:
                return {"message": msg, "length": len(msg), "includes_link": bool(tail)}
    raise ValueError(
        "Shorten the role or company name to keep all required details within 200 characters"
    )


def referral(db, request):
    job = require(db, Job, request.job_id)
    person = require(db, Contact, request.contact_id)
    if person.company != company_key(job.data["company"]):
        raise ValueError("Choose someone at this company")
    link = ""
    if request.resume_id:
        cv = require(db, Resume, request.resume_id)
        if cv.job_id != job.id:
            raise ValueError("Choose a resume for this job")
        link = next(
            (f["webViewLink"] for f in cv.drive.values() if f.get("public")), ""
        )
    skills = job.match.get("matching", [])
    return dict(
        **compose(
            person.info["name"].split()[0],
            job.data["title"],
            job.data["company"],
            link,
            skills[0] if skills else "",
        ),
        url=person.url,
    )


class Update(Input):
    job_id: PositiveInt
    resume_id: PositiveInt | None = None
    status: Literal["Saved", "Applied", "Interview", "Offer", "Rejected"]


def track(db, data):
    row = require(db, Job, data.job_id)
    if data.resume_id and require(db, Resume, data.resume_id).job_id != row.id:
        raise ValueError("Resume belongs to another job")
    row.saved = True
    db.add(Event(**data.model_dump()))
    db.flush()
    return history(db, row.id)


def history(db, job_id=None):
    stmt = select(Event).order_by(Event.id.desc())
    if job_id:
        stmt = stmt.filter_by(job_id=job_id)
    return [
        dict(
            id=e.id,
            job_id=e.job_id,
            resume_id=e.resume_id,
            status=e.status,
            created=e.created,
        )
        for e in db.scalars(stmt)
    ]
