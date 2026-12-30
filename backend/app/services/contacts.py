import csv
import io
import re
import unicodedata
from urllib.parse import urlsplit

from sqlalchemy import select

from ..config import LIMIT
from ..db import Contact


def company_key(company):
    name = unicodedata.normalize("NFKC", company).casefold()
    words = re.findall(r"\w+", name)
    while len(words) > 1 and words[-1] in {
        "inc",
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
        contact.info = info
        contact.company = company_key(info["company"])
        db.add(contact)
    return {"imported": len(rows), "skipped": skipped}


def contacts(db, company=""):
    stmt = select(Contact).order_by(Contact.id)
    if company:
        stmt = stmt.filter_by(company=company_key(company))
    return [dict(**p.info, url=p.url, id=p.id, key=p.company) for p in db.scalars(stmt)]


def ranked(db, job):
    import re

    def words(text):
        return set(re.findall(r"\w+", text.casefold())) - {
            "i",
            "ii",
            "senior",
            "junior",
            "the",
            "a",
            "of",
        }

    people = contacts(db, job.data["company"])
    for p in people:
        p["common"] = sorted(words(p["position"]) & words(job.data["title"]))
    return sorted(people, key=lambda p: (-len(p["common"]), p["name"]))
