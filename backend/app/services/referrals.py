import re
from datetime import date
from typing import Literal

from pydantic import Field, PositiveInt, StrictBool
from sqlalchemy import select

from ..config import settings
from ..db import Contact, Event, Job, Record, Resume, Share, now, record, require
from ..integrations import ranking
from ..schemas import Input
from .contacts import company_key
from .matching import contains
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
        options = [
            f"{intro} could we discuss a referral for {target}? Thanks!",
            f"{intro} may I ask for a referral for {target}?",
            *options,
        ]
        if skill:
            options.insert(
                0,
                f"{intro} My skills include {skill}. Could you refer me for {target}?",
            )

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


def latest_link(db, job_id):
    links = db.scalars(
        select(Share)
        .join(Resume)
        .where(Resume.job_id == job_id)
        .order_by(Share.created.desc())
    )
    return next((info(link) for link in links if info(link)["active"]), None)


def reviewed_link(db, job_id, message):
    """Re-check local short links after a human edit, including revoked links."""
    base = (settings.short_origin or settings.base_url).rstrip("/") + "/r/"
    if base not in message:
        return None
    ids = re.findall(re.escape(base) + r"([A-Za-z0-9_-]+)", message)
    if len(ids) != 1 or message.count(base) != 1:
        raise ValueError("Include one active resume link for this job")
    share = db.get(Share, ids[0])
    if (
        not job_id
        or not share
        or require(db, Resume, share.resume_id).job_id != job_id
        or not info(share)["active"]
    ):
        raise ValueError(
            "Resume link unavailable. Remove it or choose an active link for this job."
        )
    return info(share)


def batch_skills(job):
    """Ollama can only reorder profile-backed skill names, once per batch."""
    skills = job.match.get("matching", [])
    if settings.ai_provider != "ollama" or len(skills) < 2:
        return skills
    result = ranking.rank({"skills": skills, "projects": []}, job.data["description"])
    if not result:
        return skills
    indices = [i for i in result["skills"] if 0 <= i < len(skills)]
    return list(dict.fromkeys([skills[i] for i in indices] + skills))


def referral(db, request, *, ordered_skills=None):
    job = require(db, Job, request.job_id)
    person = require(db, Contact, request.contact_id)
    if bool(person.info.get("sample")) != (job.data.get("source") == "Sample"):
        raise ValueError("Choose a contact for this listing")
    if job.data.get("status") == "expired":
        raise ValueError("Choose an open listing")
    if company_key(person.info["company"]) != company_key(job.data["company"]):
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
    skills = job.match.get("matching", []) if ordered_skills is None else ordered_skills
    evidence = person.info["position"] + " " + person.info.get("domain", "")
    skill = next(
        (s for s in skills if contains(evidence, s)), skills[0] if skills else ""
    )
    result = compose(
        person.info["name"].split()[0],
        job.data["title"],
        job.data["company"],
        link,
        skill,
        request.alternative,
        bool(request.link_id),
    )
    return dict(
        **result,
        url=person.url,
        link=link if result["includes_link"] else "",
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
    if data.contact_id and company_key(
        require(db, Contact, data.contact_id).info["company"]
    ) != company_key(row.data["company"]):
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


def prepare(db, data, *, reviewed=False, ordered_skills=None):
    stage = "Ready" if reviewed else "Draft"
    draft = referral(db, data, ordered_skills=ordered_skills)
    person = require(db, Contact, data.contact_id)
    job = require(db, Job, data.job_id)
    item = {
        **draft,
        **data.model_dump(),
        "name": person.info["name"],
        "sample": person.info.get("sample", False),
        "company": job.data["company"],
        "title": job.data["title"],
        "state": stage,
        "manual_only": True,
        "history": [{"state": stage, "at": now()}],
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


class Batch(Input):
    job_id: PositiveInt
    contact_ids: list[PositiveInt] = Field(min_length=1, max_length=25)


def batch(db, data):
    job = require(db, Job, data.job_id)
    if job.data["source"] == "Sample" or job.data.get("status") == "expired":
        raise ValueError("Choose an open listing")
    link = latest_link(db, job.id)
    skills = batch_skills(job)
    items = []
    for cid in dict.fromkeys(data.contact_ids):
        if require(db, Contact, cid).info.get("sample"):
            raise ValueError("Choose an imported contact")
        items.append(
            prepare(
                db,
                Referral(
                    job_id=job.id,
                    contact_id=cid,
                    resume_id=link["resume_id"] if link else None,
                ),
                ordered_skills=skills,
            )
        )
    return items


class Transition(Input):
    state: Literal["Ready", "Opened", "Sent", "Accepted", "Declined"]
    confirmed: StrictBool = False
    message: str | None = Field(None, min_length=1, max_length=200)


ALLOWED = {
    "Draft": {"Ready"},
    "Ready": {"Opened", "Sent"},
    "Opened": {"Sent"},
    "Sent": {"Accepted", "Declined"},
}


def transition(db, key, change):
    row = db.get(Record, key, with_for_update=True)
    if not row or row.kind != "invitation":
        raise ValueError("Invitation unavailable")
    data = dict(row.data)
    previous = data["state"]
    if previous == "Pending":
        previous = "Ready"
    target = change.state
    if target not in ALLOWED.get(previous, set()):
        raise ValueError("Invalid invitation transition")
    if target != "Opened" and not change.confirmed:
        raise ValueError("Review and confirm this invitation individually")
    if target in {"Ready", "Opened"} and data.get("job_id"):
        job = require(db, Job, data["job_id"])
        if job.data.get("status") == "expired" or company_key(
            job.data["company"]
        ) != company_key(data["company"]):
            raise ValueError(
                "This listing changed or expired. Check the job before continuing."
            )
        if data.get("contact_id"):
            person = require(db, Contact, data["contact_id"])
            if company_key(person.info["company"]) != company_key(
                data["company"]
            ) or person.url.rstrip("/") != data["url"].rstrip("/"):
                raise ValueError("This contact changed. Prepare a new draft.")
    if target == "Ready":
        if not change.message:
            raise ValueError("Provide the reviewed message")
        data.update(message=change.message, length=len(change.message))
        checked = reviewed_link(db, data.get("job_id"), change.message)
        if checked:
            data.update(
                link=checked["url"],
                link_id=checked["id"],
                resume_id=checked["resume_id"],
                includes_link=True,
            )
        elif data.get("link"):
            if data["link"] in change.message:
                raise ValueError(
                    "The resume link changed. Remove it or prepare a new draft."
                )
            data.update(link="", link_id="", includes_link=False)
    elif change.message is not None:
        raise ValueError("Only drafts can be edited")
    if target in ("Ready", "Opened") and data.get("link"):
        share = db.get(Share, data["link"].split("/")[-1])
        if not share or not info(share)["active"]:
            raise ValueError(
                "Resume link unavailable. Remove it or prepare another draft."
            )
    stamp = now()
    history = data.get("history", [{"state": previous, "at": row.created}])
    row.data = {
        **data,
        "state": target,
        "history": [
            *history,
            {"state": target, "at": stamp, "confirmed": change.confirmed},
        ],
    }
    if target == "Sent":
        row.data = {**row.data, "sent": stamp}
        if data.get("job_id"):
            track(
                db,
                Update(
                    job_id=data["job_id"],
                    resume_id=data.get("resume_id"),
                    contact_id=data.get("contact_id"),
                    status="Referral Sent",
                ),
            )
    return row.data


def sent(db, key):
    return transition(db, key, Transition(state="Sent", confirmed=True))
