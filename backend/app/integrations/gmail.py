"""Read only matching alerts. Draft creation requires separate Gmail consent."""

import base64
import re
from email.message import EmailMessage

from bs4 import BeautifulSoup

from ..db import Job, Record, record, require
from ..schemas import candidate
from ..services.jobs import Listing, store
from .drive import service
from .job_sources import source_for


def links(part):
    for child in part.get("parts", []):
        yield from links(child)
    if part.get("mimeType") != "text/html":
        return
    html = base64.urlsafe_b64decode(part.get("body", {}).get("data", "")).decode(
        errors="replace"
    )
    for a in BeautifulSoup(html, "html.parser").select("a[href]"):
        url = a["href"]
        source = source_for(url)
        if source != "Manual" and url.startswith("https://"):
            yield source, url, a.get_text(" ", strip=True)


def ingest(db):
    api = service(db, "gmail").users().messages()
    messages = api.list(
        userId="me",
        q='newer_than:30d {subject:"job alert" subject:interview subject:application subject:assessment}',
        maxResults=40,
    ).execute(num_retries=2)
    count = 0
    for ref in messages.get("messages", []):
        key = "gmail:" + ref["id"]
        if db.get(Record, key):
            continue
        msg = api.get(userId="me", id=ref["id"], format="full").execute(num_retries=2)
        part = msg["payload"]
        subject = next(
            (h["value"] for h in part["headers"] if h["name"].lower() == "subject"), ""
        )
        found = []
        for site, url, title in links(part):
            if len(found) >= 12:
                break
            found.append(dict(site=site, url=url, title=title[:180]))
            # Only ingest complete labeled alert cards; ambiguous links require review.
            fields = re.fullmatch(r"(.{2,160}) at (.{2,160}) [·|–-] (.{2,100})", title)
            if fields and len(msg.get("snippet", "")) >= 5:
                role, company, location = fields.groups()
                try:
                    item = Listing(
                        title=role,
                        company=company,
                        location=location,
                        url=url,
                        description=msg["snippet"],
                    )
                except ValueError:
                    continue
                store(db, item)
        kind = next(
            (
                k
                for k in ["interview", "assessment", "application"]
                if k in subject.lower()
            ),
            "job alert",
        )
        record(db, "mail", dict(subject=subject[:250], category=kind, links=found), key)
        count += 1
    return {"imported": count}


def draft(db, job_id, to, follow_up):
    job = require(db, Job, job_id).data
    name = candidate(db).profile.get("name")
    if not name:
        raise ValueError("Complete your profile first")
    target = job["title"] + " at " + job["company"]
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = ("Following up on " if follow_up else "Application for ") + target
    text = (
        "I wanted to follow up on my application for "
        if follow_up
        else "I would like to apply for "
    )
    msg.set_content(
        f"Hello,\n\n{text}{target}. Please let me know if you need any additional information.\n\nThank you,\n{name}"
    )
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    result = (
        service(db, "drafts")
        .users()
        .drafts()
        .create(userId="me", body={"message": {"raw": raw}})
        .execute()
    )
    record(
        db,
        "mail",
        dict(subject=msg["Subject"], category="draft", draft_id=result["id"], links=[]),
    )
    return {"draft_id": result["id"]}
