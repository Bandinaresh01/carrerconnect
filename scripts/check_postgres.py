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


def verify_network_isolation(client, tokens):
    """Exercise the tenant router and PostgreSQL row locking with private fixtures."""
    from concurrent.futures import ThreadPoolExecutor

    from backend.tests.test_contacts import CSV
    from backend.tests.test_jobs import JOB

    def headers(token):
        return {"Authorization": "Bearer " + token, "X-CareerConnect": "1"}

    first, second = map(headers, tokens)
    for h in (first, second):
        assert client.post("/api/jobs", headers=h, json=JOB).json()["id"] == 1
        assert client.post(
            "/api/contacts", headers=h, files={"file": ("Connections.csv", CSV)}
        ).is_success
    item = client.post(
        "/api/queue/drafts", headers=first, json={"job_id": 1, "contact_ids": [1]}
    ).json()[0]
    path = "/api/queue/" + item["record_id"] + "/transition"

    def approve(h):
        return client.post(
            path,
            headers=h,
            json={"state": "Ready", "message": item["message"], "confirmed": True},
        ).status_code

    assert approve(second) == 400
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(approve, [first, first])) == [200, 400]
    for h, count in [(first, 1), (second, 0)]:
        assert (
            client.get("/api/linkedin/companies", headers=h).json()[0]["drafts"]
            == count
        )
        assert len(client.get("/api/workspace", headers=h).json()["queue"]) == count
    print("PostgreSQL invitation isolation and single approval passed")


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
        verify_network_isolation(client, keys.values())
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
