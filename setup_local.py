"""Generate independent owner, connector and encryption secrets without printing them."""

import os
import secrets
from base64 import urlsafe_b64encode
from pathlib import Path

config = Path(".env.example").read_text()
for name in ("APP_TOKEN", "MCP_TOKEN", "POSTGRES_PASSWORD"):
    config = config.replace(f"{name}=\n", f"{name}={secrets.token_urlsafe(32)}\n")
config = config.replace(
    "TOKEN_KEY=\n", "TOKEN_KEY=" + urlsafe_b64encode(os.urandom(32)).decode() + "\n"
)
with os.fdopen(os.open(".env", os.O_EXCL | os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
    f.write(config)
print("Saved .env. Use APP_TOKEN to sign in.")
