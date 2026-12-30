"""Tenant-local task journal. Jobs use routing IDs. Account mail uses short-lived encrypted proofs."""

import logging
import secrets
from datetime import UTC, datetime

from celery import Celery
from sqlalchemy import event, select

from .config import settings
from .db import Account, Job, Record, Session, Share, record, require, transaction
from .integrations import drive, gmail
from .services import jobs, matching, referrals, resumes, sharing
from .tenancy import identity

celery = Celery("careerconnect", broker=settings.redis_url or "memory://")
celery.conf.update(
    task_ignore_result=True,
    accept_content=["json"],
    task_serializer="json",
    worker_prefetch_multiplier=1,
    task_soft_time_limit=240,
    task_time_limit=300,
    beat_schedule={"daily-check": {"task": "career.tick", "schedule": 900}},
)
log = logging.getLogger(__name__)


def schedule(db):
    r = db.get(Record, "preferences")
    return (
        r.data
        if r
        else {"enabled": False, "hour": 8, "alerts": False, "reminders": True}
    )


def submit(db, action, args, key=None):
    uid = db.info.get("tenant", "owner")
    k = key or secrets.token_hex(16)
    if not db.get(Record, k):
        db.add(
            Record(
                id=k, kind="task", data=dict(action=action, args=args, status="queued")
            )
        )
        event.listen(
            db,
            "after_commit",
            lambda _: run.apply_async(args=[uid, k], task_id=k),
            once=True,
        )
    return {"task": k}


def execute(db, action, args):
    if action == "master":
        from .services.parsing import upload

        name, sealed = args
        upload(db, name, drive.cipher(db).decrypt(sealed))
        return {"processed": True}
    if action == "search":
        return jobs.search(db, jobs.Search(**args))
    if action == "resume":
        return resumes.generate(db, *args)
    if action == "drive":
        return drive.publish(db, *args[:2], **args[2])
    if action == "cloud":
        return sharing.upload(db, *args)
    if action == "share":
        return sharing.create(db, *args)
    if action == "mail":
        return gmail.ingest(db)
    if action == "draft":
        return gmail.draft(db, *args)
    if action == "revoke":
        return drive.revoke(db, *args)
    if action != "daily":
        raise ValueError("Unknown task")
    pref = schedule(db)
    if not pref["enabled"]:
        return {}
    today = datetime.now(UTC).date().isoformat()
    result = jobs.search(db, jobs.Search(refresh=True))
    matching.rematch(db)
    if pref["alerts"]:
        try:
            with db.begin_nested():
                gmail.ingest(db)
        except Exception:
            record(
                db,
                "notification",
                {
                    "text": "Could not refresh Gmail alerts. Check the connection in Integrations."
                },
                f"mail-failure:{today}",
            )
    for link in db.scalars(
        select(Share).where(
            Share.revoked.is_(False), Share.expires < datetime.now(UTC).timestamp()
        )
    ):
        record(
            db,
            "notification",
            {"text": f"Resume link ending {link.id[-5:]} expired"},
            "expired:" + link.id,
        )
    best = sorted(
        (
            j
            for j in db.scalars(select(Job))
            if j.match and j.data.get("status") == "active"
        ),
        key=lambda j: j.match["score"],
        reverse=True,
    )
    for job in best[:3]:
        record(
            db,
            "notification",
            dict(
                text=f"{job.data['title']} at {job.data['company']} · {job.match['score']}% match"
            ),
            f"{today}:{job.id}",
        )
    if pref["reminders"]:
        seen = set()
        for h in referrals.history(db):
            jid = h["job_id"]
            if jid not in seen and h.get("follow_up") == today:
                record(
                    db,
                    "notification",
                    dict(
                        text="Follow up with " + require(db, Job, jid).data["company"]
                    ),
                    f"follow:{today}:{jid}",
                )
            seen.add(jid)
    return {"fetched": result["fetched"], "warnings": result["warnings"]}


@celery.task(name="career.run", bind=True, max_retries=2)
def run(self, uid, key):
    ctx = identity.set(uid)
    action = None
    try:
        with transaction() as db:
            row = db.get(Record, key, with_for_update=True)
            if not row or row.kind != "task" or row.data["status"] != "queued":
                return
            action = row.data["action"]
            result = execute(db, action, row.data["args"])
            row.data = {"action": action, "status": "complete", "result": result}
    except Exception:
        if action in ("daily", "search", "mail") and self.request.retries < 2:
            raise self.retry(countdown=30 * (self.request.retries + 1)) from None
        if not action:
            raise ValueError("Task account unavailable") from None
        with transaction() as db:
            require(db, Record, key).data = dict(action=action, status="failed")
        log.error('{"event":"task_failed","action":"%s"}', action)
    finally:
        identity.reset(ctx)


@celery.task(name="career.tick")
def tick():
    now = datetime.now(UTC)
    with Session.begin() as db:
        ids = [
            "owner",
            *db.scalars(select(Account.id).where(Account.verified.is_(True))),
        ]
    from .tenancy import routed

    for uid in ids:
        try:
            with routed(uid) as db:
                p = schedule(db)
                if p["enabled"] and p["hour"] == now.hour:
                    submit(db, "daily", [], f"daily:{now.date()}")
        except Exception:
            log.error('{"event":"schedule_error"}')


@celery.task(name="career.account_mail", bind=True, max_retries=3)
def deliver_account_mail(self, action, sealed):
    import time

    from cryptography.fernet import Fernet, InvalidToken

    from .auth import digest, mail

    try:
        token = Fernet(settings.token_key).decrypt(sealed, ttl=1200).decode()
        with Session.begin() as db:
            email = db.scalar(
                select(Account.email).where(
                    Account.challenge == digest(action + token),
                    Account.deadline > time.time(),
                )
            )
        if email:
            mail(email, action, token)
    except InvalidToken:
        return
    except Exception:
        if self.request.retries >= 3:
            log.error('{"event":"account_mail_failed"}')
            raise ValueError("Account mail failed") from None
        raise self.retry(countdown=30 * (self.request.retries + 1)) from None
