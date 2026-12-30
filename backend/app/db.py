from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import JSON, ForeignKey, Text, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import settings


def now():
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class Candidate(Base):
    __tablename__ = "candidate"
    id: Mapped[int] = mapped_column(primary_key=True)
    preferences: Mapped[dict] = mapped_column(JSON)
    profile: Mapped[dict] = mapped_column(JSON, default=dict)
    filename: Mapped[str] = mapped_column(default="")
    master: Mapped[bytes] = mapped_column(default=b"", deferred=True)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(unique=True)
    data: Mapped[dict] = mapped_column(JSON)
    match: Mapped[dict] = mapped_column(JSON, default=dict)
    created: Mapped[str] = mapped_column(default=now)
    saved: Mapped[bool] = mapped_column(default=False)


class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (UniqueConstraint("job_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    version: Mapped[int]
    created: Mapped[str] = mapped_column(default=now)
    snapshot: Mapped[dict] = mapped_column(JSON)
    pdf: Mapped[bytes] = mapped_column(deferred=True)
    docx: Mapped[bytes] = mapped_column(deferred=True)
    drive: Mapped[dict] = mapped_column(JSON, default=dict)


class Contact(Base):
    __tablename__ = "contacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(unique=True)
    company: Mapped[str] = mapped_column(index=True)
    info: Mapped[dict] = mapped_column(JSON)


class Event(Base):
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    __tablename__ = "history"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    resume_id: Mapped[int | None] = mapped_column(ForeignKey("resumes.id"))
    status: Mapped[str]
    created: Mapped[str] = mapped_column(default=now)


class Vault(Base):
    __tablename__ = "vault"
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str] = mapped_column(Text)


engine = create_engine(settings.database_url, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)


@contextmanager
def transaction():
    from .tenancy import identity, routed

    with routed(identity.get()) as db:
        yield db


def session():
    with transaction() as db:
        yield db


def require(db, model, key):
    row = db.get(model, key)
    if row is None:
        raise ValueError("Record not found")
    return row


# Identity and session records always live in the control database.
class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password: Mapped[str]
    verified: Mapped[bool] = mapped_column(default=False)
    role: Mapped[str] = mapped_column(default="member")
    challenge: Mapped[str | None] = mapped_column(unique=True)
    deadline: Mapped[int] = mapped_column(default=0)
    otp: Mapped[str] = mapped_column(default="")
    last_step: Mapped[int] = mapped_column(default=0)
    recovery: Mapped[list] = mapped_column(JSON, default=list)
    api_key: Mapped[str | None] = mapped_column(unique=True, index=True)
    connector: Mapped[str | None] = mapped_column(unique=True)
    permission: Mapped[str] = mapped_column(default="read")
    subject: Mapped[str | None] = mapped_column(unique=True)


class LinkedIdentity(Base):
    __tablename__ = "linkedin_identities"
    account: Mapped[str] = mapped_column(primary_key=True)
    subject: Mapped[str] = mapped_column(unique=True)
    grant: Mapped[str] = mapped_column(Text)
    expires: Mapped[int]


class LinkedFlow(Base):
    __tablename__ = "linkedin_flows"
    id: Mapped[str] = mapped_column(primary_key=True)
    browser: Mapped[str]
    account: Mapped[str]
    binding: Mapped[str]
    purpose: Mapped[str]
    expires: Mapped[int] = mapped_column(index=True)


class Login(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(primary_key=True)
    account: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    until: Mapped[int]
    client: Mapped[str]


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(index=True)
    action: Mapped[str]
    created: Mapped[str] = mapped_column(default=now)


class Window(Base):
    __tablename__ = "throttle"
    key: Mapped[str] = mapped_column(primary_key=True)
    count: Mapped[int]
    until: Mapped[int] = mapped_column(index=True)


class Record(Base):
    """Tenant activity, task status and integration state. Typed at service boundaries."""

    __tablename__ = "records"
    id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(index=True)
    created: Mapped[str] = mapped_column(default=now, index=True)
    data: Mapped[dict] = mapped_column(JSON)


class Share(Base):
    __tablename__ = "shares"
    id: Mapped[str] = mapped_column(primary_key=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id"), index=True)
    fmt: Mapped[str]
    provider: Mapped[str]
    expires: Mapped[int] = mapped_column(index=True)
    revoked: Mapped[bool] = mapped_column(default=False)
    hits: Mapped[int] = mapped_column(default=0)
    created: Mapped[str] = mapped_column(default=now)


def record(db, kind, data, key=None):
    import secrets

    r = Record(id=key or secrets.token_hex(16), kind=kind, data=data)
    db.merge(r)
    return r.id


def records(db, kind, limit=100, offset=0):
    from sqlalchemy import select

    return [
        dict(**r.data, record_id=r.id, recorded=r.created)
        for r in db.scalars(
            select(Record)
            .filter_by(kind=kind)
            .order_by(Record.created.desc())
            .offset(offset)
            .limit(limit)
        )
    ]
