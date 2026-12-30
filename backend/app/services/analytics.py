import csv
import io
from collections import Counter

from sqlalchemy import func, select

from ..db import Event, Job, Record, Resume
from .intelligence import CONFIRMED


def stats(db):
    jobs = list(db.scalars(select(Job)))
    invitations = list(db.scalars(select(Record).filter_by(kind="invitation")))
    events = list(db.scalars(select(Event)))
    applied = {e.job_id for e in events if e.status == "Applied"}
    interviews = {e.job_id for e in events if e.status == "Interview"}
    return dict(
        discovered=len(jobs),
        shortlisted=sum(j.saved for j in jobs),
        resumes=db.scalar(select(func.count(Resume.id))),
        prepared=len(invitations),
        sent=sum(r.data["state"] in CONFIRMED for r in invitations),
        applied=len(applied),
        interview_percent=round(
            100 * len(interviews & applied) / max(1, len(applied)), 1
        ),
        by_company=dict(Counter(j.data["company"] for j in jobs if j.id in applied)),
    )


def export(db):
    f = io.StringIO()
    writer = csv.writer(f)
    writer.writerow(
        [
            "Company",
            "Role",
            "URL",
            "Status",
            "Recorded",
            "Applied",
            "Resume",
            "Contact",
            "Interview notes",
            "Follow up",
            "Result",
        ]
    )
    for e, j in db.execute(select(Event, Job).join(Job).order_by(Event.id.desc())):
        d = e.details or {}
        cells = [
            j.data["company"],
            j.data["title"],
            j.data["url"],
            e.status,
            e.created,
            d.get("application_date"),
            e.resume_id,
            d.get("contact_id"),
            d.get("notes"),
            d.get("follow_up"),
            d.get("result"),
        ]
        writer.writerow(
            [
                "'" + v
                if isinstance(v, str) and v.lstrip().startswith(("=", "@", "-", "+"))
                else v
                for v in cells
            ]
        )
    return f.getvalue()
