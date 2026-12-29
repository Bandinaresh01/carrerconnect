import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from pydantic import Field, HttpUrl, TypeAdapter, field_validator
from sqlalchemy import select

from ..config import settings
from ..db import Job
from ..integrations import boards
from ..schemas import Input, Short, candidate
from .matching import analyze, keywords, years


class Listing(Input):
    company: Short
    title: Short
    location: Short
    description: str = Field(min_length=5, max_length=50000)
    experience: str = Field(default="", max_length=200)
    skills: list[Short] = Field(default=[], max_length=100)
    posted: str = Field(default="", max_length=40)
    url: str = ""
    source: Short = "Manual"

    @field_validator("url")
    @classmethod
    def validate_url(cls, v):
        if v:
            url = TypeAdapter(HttpUrl).validate_python(v)
            if url.scheme != "https" or url.username:
                raise ValueError("Use HTTPS")
            return str(url)
        return v


class Search(Input):
    query: str = Field(default="", max_length=180)
    location: str = Field(default="", max_length=180)
    refresh: bool = False
    alerts: bool = False
    url: str = Field(default="", max_length=2000)
    limit: int = Field(default=60, ge=1, le=200)


def view(job):
    return dict(
        **job.data, id=job.id, match=job.match, saved=job.saved, created=job.created
    )


def store(db, item):
    d = item.model_dump()
    if not d["skills"]:
        d["skills"] = keywords(d["title"] + " " + d["description"])
    if not d["experience"]:
        m = re.search(
            r"\b(?:\d{1,2}\s*(?:\+|[-–]\s*\d+)?\s*(?:years?|yrs?)|freshers?|entry[- ]level|new grad(?:uate)?)\b",
            d["description"],
            re.I,
        )
        d["experience"] = m[0] if m else "Not listed"
    uri = urlsplit(d["url"])
    key = (
        str(uri.hostname) + uri.path.rstrip("/")
        if uri.hostname in boards.HOSTS
        else d["url"].split("#")[0]
        or "|".join([d["company"], d["title"], d["location"]]).casefold()
    )
    fp = hashlib.sha256(key.encode()).hexdigest()
    job = db.scalar(select(Job).filter_by(fingerprint=fp))
    if not job:
        job = Job(fingerprint=fp, data=d)
        db.add(job)
    row = candidate(db)
    if row.profile:
        job.match = analyze(job.data, row.profile, row.preferences)
    db.flush()
    return view(job)


def relevant(data, q, loc):
    text = " ".join(data[k] for k in ("title", "company", "description")).lower()
    return (
        not loc
        or loc.lower().replace("bangalore", "bengaluru")
        in data["location"].lower().replace("bangalore", "bengaluru")
    ) and all(w in text for w in q.lower().split())


def search(db, s):
    prefs = candidate(db).preferences
    warnings = []
    targets = {}
    if s.url:
        src, jid = boards.identify(s.url)
        if not src:
            raise ValueError(
                "Paste the listing details for this URL. Automatic lookup supports Greenhouse, Lever and Ashby."
            )
        targets[src] = {jid}
    if s.alerts:
        if not settings.imap_host:
            raise ValueError("Configure an IMAP alert folder first")
        try:
            for url in boards.alerts():
                src, jid = boards.identify(url)
                if src:
                    targets.setdefault(src, set()).add(jid)
        except Exception:
            warnings.append("Could not read job alerts")
    if s.refresh:
        for src in settings.job_boards.split(","):
            if src.strip():
                targets[src.strip()] = set()
        if not targets:
            warnings.append("No boards configured")

    def fetch(src):
        try:
            return src, list(boards.read_board(src))
        except Exception:
            return src, None

    imported = []
    pending = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for src, items in pool.map(fetch, list(targets)[:12]):
            if items is None:
                warnings.append(f"Could not read {src}")
                continue
            for d in items:
                if targets[src]:
                    if boards.identify(d["url"] or "")[1] not in targets[src]:
                        continue
                elif not relevant(d, s.query, s.location):
                    continue
                elif (
                    not s.query
                    and not s.location
                    and not any(relevant(d, "", place) for place in prefs["locations"])
                ):
                    continue
                try:
                    item = Listing(**d)
                except ValueError:
                    continue
                pending.append(item)

    # Rank across boards before limiting, so one employer cannot crowd out entry-level openings.
    def priority(item):
        text = item.title + " " + item.description[:3000]
        entry = bool(
            re.search(
                r"\b(?:junior|freshers?|entry.level|new grad(?:uate)?|university grad(?:uate)?|intern(?:ship)?|associate)\b",
                text,
                re.I,
            )
        )
        senior = bool(
            re.search(
                r"\b(?:senior|staff|principal|lead|manager|iii|iv|sr)\b",
                item.title,
                re.I,
            )
            or (years(text) or 0) > 2
        )
        role = any(
            word.lower() in item.title.lower()
            for role in prefs["roles"]
            for word in role.split()
        )
        return (role, not senior, entry)

    if "fresher" in prefs["experience"].lower():
        pending.sort(key=priority, reverse=True)
    for item in reversed(pending[: s.limit]):
        imported.append(store(db, item))
    if s.url and not imported:
        raise ValueError("Listing unavailable. Paste the job details instead.")
    rows = (
        list(reversed(imported))
        if s.url or s.alerts
        else [
            view(j)
            for j in db.scalars(select(Job).order_by(Job.id.desc()))
            if relevant(j.data, s.query, s.location)
        ]
    )
    rows.sort(key=lambda x: x["match"].get("score", 0), reverse=True)
    return {"jobs": rows[: s.limit], "warnings": warnings, "fetched": len(imported)}
