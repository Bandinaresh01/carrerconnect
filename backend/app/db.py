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
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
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
    company: Mapped[str]
    info: Mapped[dict] = mapped_column(JSON)


class Event(Base):
    __tablename__ = "history"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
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
    with Session.begin() as db:
        yield db


def session():
    with transaction() as db:
        yield db


def require(db, model, key):
    row = db.get(model, key)
    if row is None:
        raise ValueError("Record not found")
    return row
