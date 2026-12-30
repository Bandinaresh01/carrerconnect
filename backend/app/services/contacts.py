import csv
import io
import re
import unicodedata
from datetime import date
from urllib.parse import urlsplit

from pydantic import Field
from sqlalchemy import select

from ..config import LIMIT
from ..db import Contact, now, require
from ..schemas import Input


def company_key(company):
    name = unicodedata.normalize("NFKC", company).casefold()
    name = re.sub(r"\bl\.l\.c\b", "llc", name)
    words = re.findall(r"[^\W_]+", name.replace("&", " and "))
    while len(words) > 1 and words[-1] in {
        "inc",
        "incorporated",
        "llp",
        "corporation",
        "corp",
        "ltd",
        "llc",
        "limited",
        "pvt",
        "private",
        "india",
        "plc",
    }:
        words.pop()
    return " ".join(words) or name.strip()


def import_csv(db, filename, data):
    if not filename.lower().endswith(".csv") or len(data) > LIMIT:
        raise ValueError("Choose a Connections.csv up to 5 MiB")
    from ..scanning import scan

    scan(data)
    try:
        text = data.decode("utf-8-sig")
        lines = text.splitlines()
        start = next(
            i for i, s in enumerate(lines[:30]) if "First Name" in s and "Company" in s
        )
        reader = csv.DictReader(io.StringIO("\n".join(lines[start:])), strict=True)
        if not {"First Name", "Last Name", "URL", "Company", "Position"} <= set(
            reader.fieldnames
        ):
            raise StopIteration
        rows = {}
        skipped = 0
        for record in reader:
            values = [
                (record.get(k) or "").strip()
                for k in [
                    "First Name",
                    "Last Name",
                    "URL",
                    "Company",
                    "Position",
                    "Email Address",
                    "Connected On",
                ]
            ]
            first, last, url, company, position, email, date = values
            u = urlsplit(url)
            if (
                not first
                or not company
                or max(map(len, values)) > 500
                or u.scheme != "https"
                or u.netloc not in ("linkedin.com", "www.linkedin.com")
                or not re.fullmatch(r"/in/[^/\\\\\s]+/?", u.path)
            ):
                skipped += 1
                continue
            canonical = "https://www.linkedin.com" + u.path.rstrip("/")
            rows[canonical] = dict(
                name=(first + " " + last).strip(),
                position=position,
                company=company,
                email=email,
                connected=date,
            )
    except (csv.Error, StopIteration, UnicodeError, ValueError):
        raise ValueError(
            "Use an unmodified UTF-8 LinkedIn Connections.csv export"
        ) from None
    if not rows:
        raise ValueError("No usable profiles with a name, company and LinkedIn URL")
    existing = {p.url: p for p in db.scalars(select(Contact))}
    for url, info in rows.items():
        contact = existing.get(url) or Contact(url=url)
        if (
            contact.info
            and not contact.info.get("sample")
            and company_key(contact.info["company"]) == company_key(info["company"])
            and contact.info["position"] == info["position"]
        ):
            info = {**contact.info, **info}
        contact.info = {**info, "source": "LinkedIn CSV", "imported": now()}
        contact.company = company_key(info["company"])
        db.add(contact)
    return {"imported": len(rows), "skipped": skipped}


def contacts(db, company=""):
    stmt = select(Contact).order_by(Contact.id)
    key = company_key(company)
    # Recompute from the original label so older imports follow current normalization.
    return [
        {
            "source": "LinkedIn CSV",
            **p.info,
            "url": p.url,
            "id": p.id,
            "key": normalized,
        }
        for p in db.scalars(stmt)
        if (normalized := company_key(p.info["company"])) == key or not company
    ]


class Evidence(Input):
    years: int | None = Field(None, ge=0, le=80, strict=True)
    domain: str = Field("", max_length=240)
    verified_on: date | None = None


def annotate(db, contact_id, data):
    person = require(db, Contact, contact_id)
    if person.info.get("sample") or (
        data.verified_on and data.verified_on.isoformat() > now()[:10]
    ):
        raise ValueError(
            "Choose an imported contact and a verification date up to today"
        )
    person.info = {**person.info, **data.model_dump(mode="json")}
    return person.info
