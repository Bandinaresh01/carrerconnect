"""Admin-only provisioning. Each account runs a separate single-owner backend."""

import argparse
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
STORE = ROOT / "storage" / "instances"


def directory(name):
    if not re.fullmatch(r"[a-z][a-z0-9]{0,30}", name):
        raise ValueError(
            "Use a lowercase account ID starting with a letter, up to 31 letters or digits."
        )
    path = STORE / name
    if path.is_symlink():
        raise ValueError("Refusing linked account directory")
    return path


def create(name, port):
    path = directory(name)
    if not 1024 <= port <= 65535:
        raise ValueError("Choose a port from 1024 to 65535")
    STORE.mkdir(parents=True, exist_ok=True, mode=0o700)
    if any(
        dotenv_values(f, interpolate=False).get("APP_PORT") == str(port)
        for f in STORE.glob("*/.env")
    ):
        raise ValueError("Port already assigned")
    path.mkdir(mode=0o700)
    data = (ROOT / ".env.example").read_text()
    for key in ("APP_TOKEN", "MCP_TOKEN", "POSTGRES_PASSWORD"):
        data = data.replace(key + "=\n", key + "=" + secrets.token_urlsafe(32) + "\n")
    from cryptography.fernet import Fernet

    data = data.replace(
        "TOKEN_KEY=\n", "TOKEN_KEY=" + Fernet.generate_key().decode() + "\n"
    )
    data = data.replace("REGISTRATION=true", "REGISTRATION=false")
    data = data.replace("http://localhost:3000", f"http://{name}.localhost:{port}")
    data = data.replace("sqlite:///storage/career.db", f"sqlite:///{path}/career.db")
    with os.fdopen(
        os.open(path / ".env", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
    ) as file:
        file.write(data + f"\nAPP_PORT={port}\nDEMO=false\n")
    return path / ".env"


def configuration(name):
    path = directory(name)
    file = path / ".env"
    if file.is_symlink() or file.stat().st_mode & 0o077 or path.stat().st_mode & 0o077:
        raise ValueError("Require private account directory (700) and .env (600)")
    data = dotenv_values(file, interpolate=False)
    required = set(dotenv_values(ROOT / ".env.example")) | {"APP_PORT", "DEMO"}
    if (
        not set(data) <= required
        or not {
            "APP_TOKEN",
            "MCP_TOKEN",
            "TOKEN_KEY",
            "POSTGRES_PASSWORD",
            "DATABASE_URL",
            "BASE_URL",
            "APP_PORT",
            "DEMO",
        }
        <= set(data)
        or any(v is None for v in data.values())
        or data["DEMO"] != "false"
    ):
        raise ValueError("Incomplete or unexpected account settings")
    if data["DATABASE_URL"] != f"sqlite:///{path}/career.db":
        raise ValueError("Invalid account database path")
    port = int(data["APP_PORT"])
    url = urlsplit(data["BASE_URL"])
    if (
        not 1024 <= port <= 65535
        or not url.hostname
        or url.username
        or url.path
        or url.query
        or url.fragment
        or (
            url.scheme != "https"
            and data["BASE_URL"] != f"http://{name}.localhost:{port}"
        )
    ):
        raise ValueError("Use the generated local origin or a dedicated HTTPS origin")
    for other in STORE.glob("*/.env"):
        if other == file:
            continue
        peer = dotenv_values(other, interpolate=False)
        if url.hostname == urlsplit(peer.get("BASE_URL", "")).hostname or any(
            data[k] == peer.get(k)
            for k in (
                "APP_PORT",
                "APP_TOKEN",
                "MCP_TOKEN",
                "POSTGRES_PASSWORD",
                "TOKEN_KEY",
            )
        ):
            raise ValueError(
                "Each account needs independent credentials, host and port"
            )
    # Older instance files predate LinkedIn. Never inherit the root app's grant settings.
    for key in (
        "LINKEDIN_CLIENT_ID",
        "LINKEDIN_CLIENT_SECRET",
        "LINKEDIN_REDIRECT_URI",
    ):
        data.setdefault(key, "")
    return data


def launch(name, mode):
    data = configuration(name)
    file = directory(name) / ".env"
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in data and not k.startswith(("COMPOSE_", "CC_"))
    }
    os.chdir(ROOT)
    if mode == "local":
        env.update(data)
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
        )
        os.execve(
            sys.executable,
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app.main:app",
                "--port",
                data["APP_PORT"],
                "--no-access-log",
            ],
            env,
        )
    env["CC_ENV_FILE"] = str(file)
    args = ["docker", "compose", "--env-file", str(file), "-p", "career_" + name]
    args += {
        "up": ["up", "--build", "-d"],
        "down": ["down"],
        "check": ["config", "-q"],
    }[mode]
    subprocess.run(args, env=env, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["create", "local", "up", "down", "check"])
    parser.add_argument("name")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    try:
        if args.mode == "create":
            if not args.port:
                parser.error("Supply --port for create")
            print("Private settings saved to", create(args.name, args.port))
        else:
            launch(args.name, args.mode)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
