from datetime import date
from typing import Literal

from pydantic import Field, PositiveInt
from sqlalchemy import select

from ..db import Contact, Event, Job, Record, Resume, Share, now, record, require
from ..schemas import Input
from .contacts import company_key
from .sharing import info


class Referral(Input):
    alternative: bool = False
    link_id: str = ""
    job_id: PositiveInt
    contact_id: PositiveInt
    resume_id: PositiveInt | None = None


def compose(first, role, company, link="", skill="", alternative=False, required=False):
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
    if alternative:
        options = options[1:] + options[:1]
    for tail in (
        ([f" Resume: {link}"] if required else [f" Resume: {link}", ""])
        if link
        else [""]
    ):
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
        links = db.scalars(
            select(Share).where(Share.resume_id == cv.id).order_by(Share.created.desc())
        )
        link = next(
            (
                info(lk)["url"]
                for lk in links
                if info(lk)["active"]
                and (not request.link_id or lk.id == request.link_id)
            ),
            "",
        )
    if request.link_id and not link:
        raise ValueError("Select a valid active link for this resume")
    skills = job.match.get("matching", [])
    return dict(
        **compose(
            person.info["name"].split()[0],
            job.data["title"],
            job.data["company"],
            link,
            skills[0] if skills else "",
            request.alternative,
            True,
        ),
        url=person.url,
        link=link,
        alternative=request.alternative,
    )


class Update(Input):
    job_id: PositiveInt
    resume_id: PositiveInt | None = None
    status: Literal[
        "Discovered",
        "Saved",
        "Interested",
        "Resume Prepared",
        "Referral Prepared",
        "Referral Sent",
        "Applied",
        "Assessment",
        "Interview",
        "Offer",
        "Selected",
        "Rejected",
        "Withdrawn",
    ]
    notes: str = Field(default="", max_length=4000)
    result: str = Field(default="", max_length=300)
    follow_up: date | None = None
    application_date: date | None = None
    contact_id: PositiveInt | None = None


def track(db, data):
    row = require(db, Job, data.job_id)
    if data.resume_id and require(db, Resume, data.resume_id).job_id != row.id:
        raise ValueError("Resume belongs to another job")
    row.saved = True
    if data.contact_id and require(db, Contact, data.contact_id).company != company_key(
        row.data["company"]
    ):
        raise ValueError("Wrong company")
    main = {"job_id", "resume_id", "status"}
    db.add(
        Event(
            **data.model_dump(include=main),
            details=data.model_dump(mode="json", exclude=main),
        )
    )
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
            **(e.details or {}),
        )
        for e in db.scalars(stmt)
    ]


def prepare(db, data):
    draft = referral(db, data)
    person = require(db, Contact, data.contact_id)
    job = require(db, Job, data.job_id)
    item = {
        **draft,
        **data.model_dump(),
        "name": person.info["name"],
        "sample": person.info.get("sample", False),
        "company": job.data["company"],
        "title": job.data["title"],
        "state": "Pending",
    }
    key = record(db, "invitation", item)
    track(
        db,
        Update(
            job_id=job.id,
            contact_id=person.id,
            resume_id=data.resume_id,
            status="Referral Prepared",
        ),
    )
    return dict(**item, record_id=key)


def sent(db, key):
    row = db.get(Record, key, with_for_update=True)
    if not row:
        raise ValueError("No pending invitation")
    if row.kind != "invitation" or row.data["state"] != "Pending":
        raise ValueError("No pending invitation")
    row.data = {**row.data, "state": "Sent", "sent": now()}
    if not row.data["job_id"]:
        return row.data
    track(
        db,
        Update(
            job_id=row.data["job_id"],
            resume_id=row.data["resume_id"],
            contact_id=row.data["contact_id"],
            status="Referral Sent",
        ),
    )
    return row.data
