"""Private Drive and S3 object access through revocable bearer links."""

import secrets
import time

from sqlalchemy import select, update

from ..config import settings
from ..db import Account, Resume, Session, Share, record, require
from ..integrations import drive
from ..tenancy import routed
from .resumes import TYPES


def origin():
    url = (settings.short_origin or settings.base_url).rstrip("/")
    if not url.startswith("https://"):
        raise ValueError("Configure an HTTPS SHORT_ORIGIN before sharing")
    return url


def s3():
    import boto3

    if not settings.s3_bucket:
        raise ValueError("Configure S3_BUCKET first")
    return boto3.client(
        "s3", endpoint_url=settings.s3_endpoint or None, region_name=settings.s3_region
    )


def upload(db, resume_id, fmt, confirmed):
    if confirmed is not True:
        raise ValueError("Approve this upload first")
    if settings.storage_provider == "drive":
        return drive.publish(db, resume_id, fmt, confirm_upload=True)
    row = require(db, Resume, resume_id)
    key = "s3_" + fmt
    if key in row.drive:
        return row.drive[key]
    tenant = db.info.get("tenant", "owner")
    path = f"{tenant}/{row.job_id}/{row.id}/v{row.version}.{fmt}"
    client = s3()
    client.put_object(
        Bucket=settings.s3_bucket,
        Key=path,
        Body=getattr(row, fmt),
        ContentType=TYPES[fmt],
    )
    item = dict(
        id=path,
        provider="s3",
        original=f"s3://{settings.s3_bucket}/{path}",
        public=False,
        size=len(getattr(row, fmt)),
        type=TYPES[fmt],
        version=row.version,
        job_id=row.job_id,
        created=row.created,
    )
    row.drive = {**row.drive, key: item}
    return item


def read_cloud(db, row, provider, fmt):
    if provider == "drive":
        item = row.drive.get(fmt)
        if not item:
            raise ValueError("Upload this format to Drive first")
        data = (
            drive.service(db)
            .files()
            .get_media(fileId=item["id"])
            .execute(num_retries=2)
        )
    else:
        item = row.drive.get("s3_" + fmt)
        if not item:
            raise ValueError("Upload this format to object storage first")
        data = (
            s3()
            .get_object(Bucket=settings.s3_bucket, Key=item["id"])["Body"]
            .read(len(getattr(row, fmt)) + 1)
        )
    if data != getattr(row, fmt):
        raise ValueError("Cloud version differs. Sharing blocked")
    return data


def info(link):
    return dict(
        id=link.id,
        url=origin() + "/r/" + link.id,
        resume_id=link.resume_id,
        format=link.fmt,
        provider=link.provider,
        expires=link.expires,
        hits=link.hits,
        revoked=link.revoked,
        active=not link.revoked and link.expires > time.time(),
    )


def create(db, resume_id, fmt, days, approved):
    if approved is not True:
        raise ValueError("Explicit sharing consent required")
    origin()
    row = require(db, Resume, resume_id)
    provider = settings.storage_provider
    read_cloud(db, row, provider, fmt)
    uid = db.info.get("tenant", "owner")
    link = Share(
        id=uid[:12] + "-" + secrets.token_urlsafe(16),
        resume_id=row.id,
        fmt=fmt,
        provider=provider,
        expires=int(time.time()) + 86400 * days,
    )
    db.add(link)
    db.flush()
    record(db, "share.created", {"ref": link.id[-6:]})
    return info(link)


def change(db, key, days=0):
    link = require(db, Share, key)
    if days:
        if link.revoked:
            raise ValueError("Revoked links cannot be renewed")
        link.expires = int(time.time()) + days * 86400
    else:
        link.revoked = True
    record(db, "share.renewed" if days else "share.revoked", {"ref": key[-6:]})
    return info(link)


def public(key):
    import re

    if not re.fullmatch(r"(?:owner|[0-9a-f]{12})-[a-zA-Z0-9_-]{22}", key):
        raise ValueError
    prefix = key.split("-", 1)[0]
    uid = "owner"
    if prefix != "owner":
        with Session.begin() as control:
            uid = control.scalar(
                select(Account.id).where(Account.id.startswith(prefix))
            )
            if not uid:
                raise ValueError
    with routed(uid) as db:
        link = require(db, Share, key)
        if not info(link)["active"]:
            raise ValueError
        data = read_cloud(
            db, require(db, Resume, link.resume_id), link.provider, link.fmt
        )
        if not db.execute(
            update(Share)
            .where(
                Share.id == key, Share.revoked.is_(False), Share.expires > time.time()
            )
            .values(hits=Share.hits + 1)
        ).rowcount:
            raise ValueError
        record(db, "share.opened", {"ref": key[-6:]})
        return data, link.fmt


def links(db):
    return [info(s) for s in db.scalars(select(Share).order_by(Share.created.desc()))]
