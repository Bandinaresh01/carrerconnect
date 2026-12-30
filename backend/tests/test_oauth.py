"""Run the OAuth app in an isolated interpreter with a test issuer and local signing key."""

import os
import subprocess
import sys


def test_mcp_oauth():
    env = dict(
        os.environ,
        BASE_URL="https://app.example.org",
        MCP_ISSUER="https://issuer.example.org",
        MCP_JWKS_URL="https://issuer.example.org/keys",
        MCP_SUBJECT="owner",
    )
    subprocess.run(
        [sys.executable, "-m", "backend.tests.test_oauth"], env=env, check=True
    )


def exercise():
    import time
    from types import SimpleNamespace
    from unittest.mock import patch

    import jwt
    from cryptography.hazmat.primitives.asymmetric import ec
    from fastapi.testclient import TestClient

    from backend.app.main import app

    key = ec.generate_private_key(ec.SECP256R1())
    origin = os.environ["BASE_URL"]
    issuer = os.environ["MCP_ISSUER"]
    now = int(time.time())
    claims = dict(
        iss=issuer,
        sub="owner",
        scope="careerconnect",
        aud=origin + "/mcp",
        exp=now + 300,
        iat=now,
    )
    with (
        patch.object(
            jwt.PyJWKClient,
            "get_signing_key_from_jwt",
            return_value=SimpleNamespace(key=key.public_key()),
        ),
        TestClient(app, base_url=origin) as client,
    ):
        metadata = client.get("/.well-known/oauth-protected-resource/mcp").json()
        assert metadata["resource"] == claims["aud"]
        assert metadata["authorization_servers"] == [issuer]

        def call(tool=None, **changes):
            token = jwt.encode({**claims, **changes}, key, algorithm="ES256")
            return client.post(
                "/mcp",
                headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/json, text/event-stream",
                },
                json={
                    "jsonrpc": "2.0",
                    "method": "tools/call" if tool else "tools/list",
                    "params": {"name": tool, "arguments": {"refresh": False}}
                    if tool
                    else {},
                    "id": 1,
                },
            )

        assert call(sub="someone-else").status_code == 401
        assert call(aud=origin + "/other").status_code == 401
        assert call(exp=now - 10).status_code == 401
        assert call(scope="other").status_code == 403
        assert len(call().json()["result"]["tools"]) == 17
        from sqlalchemy import create_engine
        from sqlalchemy.pool import StaticPool

        from backend.app.db import Base, Session

        engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(engine)
        Session.configure(bind=engine)
        assert call("search_jobs").json()["result"]["isError"]
        assert (
            call("search_jobs", scope="careerconnect careerconnect.write").json()[
                "result"
            ]["structuredContent"]["jobs"]
            == []
        )


if __name__ == "__main__":
    exercise()
