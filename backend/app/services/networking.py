"""User-entered LinkedIn data only. Profile and job links never become HTTP targets."""

import re
from urllib.parse import parse_qs, quote, unquote, urlsplit

from pydantic import Field, PositiveInt

from ..db import Contact, Job, now, record, require
from ..schemas import Input, Short, candidate
from . import jobs, referrals
from .contacts import company_key
from .matching import keywords


def linkedin_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not re.fullmatch(
        r"(?:(?:www|[a-z]{2})\.)?linkedin\.com", parsed.netloc
    ):
        raise ValueError("Use an HTTPS LinkedIn URL")
    return parsed


def job_url(url):
    parsed = linkedin_url(url)
    match = re.fullmatch(r"/jobs/view/(?:[^/]+-)?(\d{1,24})/?", parsed.path)
    key = match[1] if match else parse_qs(parsed.query).get("currentJobId", [""])[0]
    if not parsed.path.startswith("/jobs/") or not re.fullmatch(r"[0-9]{1,24}", key):
        raise ValueError("Select a specific LinkedIn job and paste its full URL.")
    return "https://www.linkedin.com/jobs/view/" + key + "/"


def person_url(url):
    parsed = linkedin_url(url)
    match = re.fullmatch(r"/in/([\w-]{1,180})/?", unquote(parsed.path))
    if not match:
        raise ValueError("Use a LinkedIn /in/ profile URL.")
    return "https://www.linkedin.com/in/" + quote(match[1])


class JobCard(Input):
    title: Short
    company: Short
    location: Short
    url: str = Field(max_length=2048)
    description: str = Field(min_length=5, max_length=50000)


def save(db, data):
    item = jobs.Listing(**{**data.model_dump(), "url": job_url(data.url)})
    saved = jobs.store(db, item, replace_manual=True)
    row = require(db, Job, saved["id"])
    row.saved = True
    return jobs.view(row)


class Outreach(Input):
    name: Short
    company: Short
    url: str = Field(max_length=2048)
    job_id: PositiveInt | None = None
    contact_id: PositiveInt | None = None
    role: str = Field(default="", max_length=180)


class Generation(Outreach):
    alternative: bool = False


class Invitation(Outreach):
    message: str = Field(min_length=1, max_length=200)


def details(db, data):
    url = person_url(data.url)
    if data.contact_id:
        contact = require(db, Contact, data.contact_id)
        if (
            contact.info.get("sample")
            or person_url(contact.url) != url
            or company_key(contact.info["company"]) != company_key(data.company)
        ):
            raise ValueError("Choose a matching contact or enter a profile manually.")
    if data.job_id:
        job = require(db, Job, data.job_id)
        if job.data.get("status") == "expired" or job.data.get("source") == "Sample":
            raise ValueError("Choose an open listing")
        if company_key(job.data["company"]) != company_key(data.company):
            raise ValueError("Select a job at this company.")
        return url, job.data["title"], job.match.get("matching", [])
    return (
        url,
        data.role or "open roles",
        keywords(candidate(db).profile.get("skills", "")),
    )


def draft(db, data):
    _, role, skills = details(db, data)
    first = data.name.split()[0]
    link = referrals.latest_link(db, data.job_id) if data.job_id else None
    return referrals.compose(
        first,
        role,
        data.company,
        link["url"] if link else "",
        skills[0] if skills else "",
        data.alternative,
    )


def prepare(db, data):
    url, title, _ = details(db, data)
    included = referrals.reviewed_link(db, data.job_id, data.message)
    item = dict(
        name=data.name,
        company=data.company,
        title=title,
        url=url,
        job_id=data.job_id,
        contact_id=data.contact_id,
        resume_id=included["resume_id"] if included else None,
        link=included["url"] if included else "",
        message=data.message,
        length=len(data.message),
        state="Ready",
        history=[{"state": "Ready", "at": now()}],
        sample=False,
        manual_only=True,
    )
    key = record(db, "invitation", item)
    if data.job_id:
        referrals.track(
            db,
            referrals.Update(
                job_id=data.job_id,
                contact_id=data.contact_id,
                status="Referral Prepared",
            ),
        )
    # Retain the v1 submission response for older clients.
    return {**item, "record_id": key, "state": "Pending", "stage": "Ready"}
