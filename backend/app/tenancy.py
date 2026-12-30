"""Schema names are derived exclusively from verified control records."""

import re
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session as SQLSession
from sqlalchemy.pool import NullPool

from .db import Account, Base, Session

identity = ContextVar("identity", default="owner")


def schema(uid):
    if not re.fullmatch("[a-f0-9]{32}", uid):
        raise ValueError("Invalid account")
    return "cc_" + uid


def tables():
    return [
        t
        for t in Base.metadata.sorted_tables
        if t.name
        not in {
            "accounts",
            "sessions",
            "audit",
            "throttle",
            "linkedin_identities",
            "linkedin_flows",
        }
    ]


def location(engine, uid):
    if not engine.url.database:
        from .config import settings

        return Path(settings.tenant_dir) / (schema(uid) + ".db")
    return Path(engine.url.database).parent / "tenants" / (schema(uid) + ".db")


def provision(db, uid):
    if db.bind.dialect.name == "postgresql":
        conn = db.connection()
        conn.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS " + schema(uid))
        # Explicit DDL translation, restored before control-plane flush.
        conn.execution_options(schema_translate_map={None: schema(uid)})
        try:
            Base.metadata.create_all(conn, tables=tables())
        finally:
            conn.execution_options(schema_translate_map=None)
    else:
        path = location(db.bind, uid)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
        target = create_engine("sqlite:///" + str(path), poolclass=NullPool)
        Base.metadata.create_all(target, tables=tables())


def destroy(db, uid):
    if db.bind.dialect.name == "postgresql":
        db.connection().exec_driver_sql(
            "DROP SCHEMA IF EXISTS " + schema(uid) + " CASCADE"
        )
    else:
        location(db.bind, uid).unlink(missing_ok=True)


@contextmanager
def routed(uid):
    if uid == "owner":
        with Session.begin() as db:
            yield db
        return
    with Session.begin() as control:
        if not control.get(Account, uid) or not control.get(Account, uid).verified:
            raise ValueError("Account unavailable")
        engine = control.bind
    if engine.dialect.name == "postgresql":
        bind = engine.execution_options(schema_translate_map={None: schema(uid)})
    else:
        path = location(engine, uid)
        if not path.is_file():
            raise ValueError("Missing tenant database")
        bind = create_engine("sqlite:///" + str(path), poolclass=NullPool)
    with SQLSession(bind, expire_on_commit=False) as db, db.begin():
        db.info["tenant"] = uid
        yield db
