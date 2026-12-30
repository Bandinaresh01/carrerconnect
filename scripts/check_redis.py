"""Exercise the real broker, worker and database handoff without using external services."""

import os
import subprocess
import tempfile
import time
from pathlib import Path

if (
    os.getenv("CC_SECRET_ID")
    or os.getenv("CC_SECRETS_DIR")
    or os.getenv("PRODUCTION", "").lower() in {"1", "yes", "true"}
):
    raise SystemExit(
        "Run this check in a separate development environment without managed secrets."
    )


def run():
    with tempfile.TemporaryDirectory() as tmp:
        docker = ["docker", "--host=unix:///var/run/docker.sock"]
        cid = (
            subprocess.check_output(
                docker
                + ["run", "--rm", "-d", "-p", "127.0.0.1:16379:6379", "redis:7-alpine"]
            )
            .decode()
            .strip()
        )
        worker = None
        try:
            os.environ.update(
                REDIS_URL="redis://127.0.0.1:16379/0",
                DATABASE_URL="sqlite:///" + str(Path(tmp) / "test.db"),
                JOB_BOARDS="",
                DEMO="false",
                AI_PROVIDER="local",
            )
            from backend.app.db import Base, Record, engine, transaction
            from backend.app.worker import submit

            Base.metadata.create_all(engine)
            worker = subprocess.Popen(
                [
                    "celery",
                    "-A",
                    "backend.app.worker:celery",
                    "worker",
                    "-P",
                    "solo",
                    "--without-gossip",
                    "--without-mingle",
                    "-l",
                    "WARNING",
                ]
            )
            with transaction() as db:
                task = submit(db, "search", {"refresh": False})["task"]
            for _ in range(120):
                if worker.poll() is not None:
                    raise RuntimeError("Worker stopped")
                with transaction() as db:
                    r = db.get(Record, task)
                    if r.data["status"] == "complete":
                        assert r.data["result"]["jobs"] == []
                        print("Real Redis and Celery task passed")
                        return
                time.sleep(1)
            raise RuntimeError("Worker timed out")
        finally:
            if worker:
                worker.terminate()
                worker.wait(timeout=60)
            subprocess.run(docker + ["stop", cid], check=True)


if __name__ == "__main__":
    run()
