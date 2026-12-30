"""Tenant-local employer projections and evidence-based professional matching."""

import re
from datetime import date

from sqlalchemy import select

from ..db import Event, Job, Record, now
from .contacts import company_key, contacts
from .matching import contains, years

RECRUITER = r"\b(recruit\w*|talent[- ]acquisition|talent partner|sourcer|talent sourcing|staffing|hiring specialist)\b"
TECH = r"\b(technical|tech|engineering|engineer|developer|backend|frontend|infrastructure|software|technology|it|data|devops|cloud)\b"
DOMAINS = "backend frontend platform infrastructure security cloud mobile product data software devops analytics web payments systems hardware robotics".split()


def category(position):
    def has(pattern):
        return bool(re.search(pattern, position, re.I))

    if has(RECRUITER):
        return "Recruiter"
    if has(TECH):
        if has(r"\b(manager|director|head|vp)\b"):
            return "Engineering manager"
        if has(r"\b(lead|architect)\b"):
            return "Technical lead"
        if has(r"\b(sr|senior|staff|principal)\b"):
            return "Senior engineer"
        return "Technical professional"
    return "Other"


def domain_tags(job):
    text = job.data["title"] + " " + job.data["description"]
    return {s for s in DOMAINS if contains(text, s)} | set(job.data["skills"])


def rank(person, job, tags=None):
    role = person["position"]
    kind = category(role)
    same = person["key"] == company_key(job.data["company"])
    evidence = role + " " + person.get("domain", "")
    title = job.data["title"]
    if tags is None:
        tags = domain_tags(job)
    common = sorted(s for s in tags if contains(evidence, s))
    shared = sorted(set(common).intersection(job.match.get("matching", [])))
    tech = bool(
        re.search(TECH, title, re.I)
        or (set(job.data["skills"]) - {"Excel", "Power BI", "Tableau", "Figma"})
    )
    aligned = bool(common or (tech and re.search(TECH, evidence, re.I)))
    recruiting = kind == "Recruiter"
    relevant = recruiting and aligned
    seniority = {
        "Engineering manager": 20,
        "Technical lead": 15,
        "Senior engineer": 10,
    }.get(kind, 0)
    parts = {
        "company": 25 if same else 0,
        "function": 15 if aligned else 0,
        "domain": min(15, 5 * len(common) + 5 * len(shared)),
        "experience": min(5, person.get("years") or 0),
        "seniority": seniority,
        "recruitment": 20 if relevant else 5 if recruiting else 0,
    }
    tier = 0 if relevant else {20: 1, 15: 2, 10: 3}.get(seniority, 4)
    return dict(
        **person,
        kind=kind,
        common=common,
        shared=shared,
        points=parts,
        score=sum(parts.values()),
        priority=tier,
    )


def ranked(db, job):
    tags = domain_tags(job)
    people = (
        rank(p, job, tags)
        for p in contacts(db, job.data["company"])
        if not p.get("sample")
    )
    return sorted(
        people,
        key=lambda p: (p["priority"], -p["score"], p["name"].casefold(), p["id"]),
    )


def age(posted):
    try:
        days = (date.fromisoformat(now()[:10]) - date.fromisoformat(posted[:10])).days
        return days if days >= 0 else None
    except (ValueError, TypeError):
        return None


def levels(data):
    text = " ".join([data["title"], data.get("experience", ""), data["description"]])
    minimum = years(text)
    fresh = minimum == 0 or (
        minimum is None
        and bool(
            re.search(
                r"\b(freshers?|new grad(?:uate)?s?|entry[- ]level|no experience required|graduate trainee)\b",
                text,
                re.I,
            )
        )
    )
    return {"fresher": fresh, "early": fresh or minimum in (1, 2)}


def openings(db):
    jobs = [
        j
        for j in db.scalars(select(Job))
        if j.data["source"] != "Sample" and j.data.get("status") != "expired"
    ]
    return sorted(
        jobs,
        key=lambda j: (
            -j.match.get("score", -1),
            age(j.data.get("posted"))
            if age(j.data.get("posted")) is not None
            else 10**6,
            -j.id,
        ),
    )


def discovery(db):
    return [
        dict(id=j.id, days=age(j.data.get("posted")), **levels(j.data))
        for j in openings(db)
    ]


CONFIRMED = {"Sent", "Accepted", "Declined"}


def companies(db):
    rows = {}

    def group(name):
        key = company_key(name)
        if key not in rows:
            rows[key] = dict(
                key=key,
                name=name,
                jobs=[],
                matched=0,
                employees=0,
                recruiters=0,
                drafts=0,
                confirmed=0,
                applications=0,
            )
        return rows[key]

    for job in openings(db):
        row = group(job.data["company"])
        row["jobs"].append(job.id)
        if job.match.get("matching"):
            row["matched"] += 1
    for p in contacts(db):
        if not p.get("sample"):
            row = group(p["company"])
            row["employees"] += 1
            if category(p["position"]) == "Recruiter":
                row["recruiters"] += 1
    for invitation in db.scalars(select(Record).filter_by(kind="invitation")):
        item = invitation.data
        if not item.get("sample"):
            row = group(item["company"])
            row["confirmed" if item["state"] in CONFIRMED else "drafts"] += 1
    for job in db.scalars(
        select(Job).join(Event).where(Event.status == "Applied")
    ).unique():
        if job.data["source"] != "Sample":
            group(job.data["company"])["applications"] += 1
    return sorted(
        rows.values(), key=lambda r: (-r["matched"], -len(r["jobs"]), r["key"])
    )
