import os
import secrets
import subprocess
import time

if (
    os.getenv("CC_SECRET_ID")
    or os.getenv("CC_SECRETS_DIR")
    or os.getenv("PRODUCTION", "").lower() in {"1", "yes", "true"}
):
    raise SystemExit(
        "Run this check in a separate development environment without managed secrets."
    )

password = secrets.token_urlsafe(32)
os.environ["DATABASE_URL"] = (
    "postgresql+psycopg://career:" + password + "@127.0.0.1:55432/career"
)
os.environ["POSTGRES_PASSWORD"] = password
docker = ["docker", "--host=unix:///var/run/docker.sock"]
cid = (
    subprocess.check_output(
        docker
        + [
            "run",
            "-d",
            "--rm",
            "--tmpfs",
            "/var/lib/postgresql/data:rw,size=256m",
            "-e",
            "POSTGRES_USER=career",
            "-e",
            "POSTGRES_PASSWORD",
            "-p",
            "127.0.0.1:55432:5432",
            "postgres:16-alpine",
        ]
    )
    .decode()
    .strip()
)
try:
    import psycopg

    for _ in range(90):
        try:
            with psycopg.connect(
                host="127.0.0.1",
                port=55432,
                dbname="career",
                user="career",
                password=password,
                connect_timeout=2,
            ):
                break
        except psycopg.OperationalError:
            time.sleep(1)
    else:
        raise RuntimeError("PostgreSQL did not become ready")
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    subprocess.run(["alembic", "check"], check=True)
    from concurrent.futures import ThreadPoolExecutor

    from backend.app.db import Account, Session, Vault
    from backend.app.schemas import candidate
    from backend.app.tenancy import provision, routed

    tenants = [secrets.token_hex(16) for _ in range(2)]
    for uid in tenants:
        with Session.begin() as db:
            db.add(
                Account(
                    id=uid,
                    email=uid + "@example.org",
                    password=secrets.token_urlsafe(),
                    verified=True,
                )
            )
            provision(db, uid)
        with routed(uid) as db:
            candidate(db).profile = {"name": uid}
            db.add(Vault(key="google", value=uid))

    def verify(uid):
        with routed(uid) as db:
            assert candidate(db).profile["name"] == uid
            assert db.get(Vault, "google").value == uid

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(verify, tenants * 20))
    from fastapi.testclient import TestClient

    from backend.app.auth import digest
    from backend.app.main import app

    keys = {uid: secrets.token_urlsafe(32) for uid in tenants}
    with Session.begin() as db:
        for uid in tenants:
            db.get(Account, uid).api_key = digest(keys[uid])
    with TestClient(app) as client:

        def request(uid):
            response = client.get(
                "/api/profile", headers={"Authorization": "Bearer " + keys[uid]}
            )
            assert response.json()["profile"]["name"] == uid

        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(request, tenants * 10))
    print("Concurrent PostgreSQL isolation passed")

    def run(*args):
        return subprocess.check_output([*docker, "exec", cid, *args])

    run("pg_dump", "-U", "career", "-Fc", "-f", "/tmp/db.dump", "career")
    run("createdb", "-U", "career", "recovery")
    run(
        "pg_restore",
        "--exit-on-error",
        "-U",
        "career",
        "-d",
        "recovery",
        "/tmp/db.dump",
    )
    for uid in tenants:
        from backend.app.tenancy import schema

        assert (
            run(
                "psql",
                "-U",
                "career",
                "-d",
                "recovery",
                "-Atc",
                "SELECT value FROM " + schema(uid) + ".vault WHERE key='google'",
            )
            .decode()
            .strip()
            == uid
        )
    print("PostgreSQL dump and restore passed")
finally:
    subprocess.run(docker + ["stop", cid], check=True)
