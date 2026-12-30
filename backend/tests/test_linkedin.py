import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from backend.app.config import settings
from backend.app.db import LinkedIdentity, Session
from backend.app.integrations import linkedin as li

MOCK_ACCESS = "sensitive-value"


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(settings, "linkedin_client_id", "local-client")
    monkeypatch.setattr(settings, "linkedin_client_secret", "local-secret")
    monkeypatch.setattr(
        settings, "linkedin_redirect_uri", settings.base_url + "/api/linkedin/callback"
    )
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        li.keys,
        "get_signing_key_from_jwt",
        lambda _: SimpleNamespace(key=key.public_key()),
    )
    data = {"subject": "member-A", "aud": "local-client", "status": 200}

    def token(url, **kwargs):
        assert (
            url == li.ISSUER + "/v2/accessToken" and kwargs["data"]["code"] == "valid"
        )
        now = int(time.time())
        signed = jwt.encode(
            dict(
                iss=li.ISSUER,
                aud=data["aud"],
                sub=data["subject"],
                exp=now + 500,
                iat=now,
            ),
            key,
            algorithm="RS256",
        )
        return httpx.Response(
            200,
            json=dict(id_token=signed, access_token=MOCK_ACCESS, expires_in=3600),
            request=httpx.Request("POST", url),
        )

    def info(url, **kwargs):
        assert (
            url == li.USERINFO
            and kwargs["headers"]["Authorization"] == "Bearer sensitive-value"
        )
        return httpx.Response(
            data["status"],
            json=dict(
                sub=data["subject"],
                name="A Person",
                email="a@example.org",
                extra="filtered",
            ),
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(
        li,
        "httpx",
        SimpleNamespace(
            post=token,
            get=info,
            HTTPError=httpx.HTTPError,
            HTTPStatusError=httpx.HTTPStatusError,
        ),
    )
    return data


def start(client, login=False):
    res = client.post(
        "/api/auth/linkedin/start" if login else "/api/linkedin/connect", json={}
    )
    assert res.is_success and "local-secret" not in res.text
    url = urlsplit(res.json()["url"])
    assert url.hostname == "www.linkedin.com"
    q = parse_qs(url.query)
    assert q["scope"] == ["openid profile email"]
    return q["state"][0]


def complete(client, state):
    res = client.get(
        "/api/linkedin/callback",
        params={"state": state, "code": "valid"},
        follow_redirects=False,
    )
    assert res.status_code == 303
    return res.headers["location"]


def test_no_credentials(client):
    assert not client.get("/api/linkedin/profile").json()["configured"]
    assert client.post("/api/auth/linkedin/start", json={}).status_code == 503


def test_account_flow(client, signup, provider):
    signup[0]("member")
    state = start(client)
    assert complete(client, "wrong") == "/#linkedin/error"
    assert complete(client, state) == "/#linkedin/connected"
    assert complete(client, state) == "/#linkedin/error"
    res = client.get("/api/linkedin/profile")
    assert res.json()["profile"]["name"] == "A Person"
    assert all(
        s not in res.text
        for s in ("sensitive-value", "local-secret", "filtered", "member-A")
    )
    with Session.begin() as db:
        row = db.query(LinkedIdentity).one()
        assert "sensitive-value" not in row.grant and "a@example.org" not in row.grant
    client.post("/api/logout", json={})
    assert complete(client, start(client, True)) == "/#linkedin-login"
    proof = client.cookies.get("li_proof")
    assert client.post("/api/auth/linkedin/finish", json={}).is_success
    assert client.get("/api/auth/me").json()["email"] == "member@example.com"
    client.cookies.set("li_proof", proof)
    assert client.post("/api/auth/linkedin/finish", json={}).status_code == 401
    assert client.post("/api/linkedin/refresh", json={}).json()["linked"]
    provider["status"] = 401
    assert client.post("/api/linkedin/refresh", json={}).json()["expired"]
    assert client.get("/api/linkedin/profile").json()["profile"] == {}
    assert not client.post("/api/linkedin/disconnect", json={}).json()["linked"]
    provider["status"] = 200
    assert complete(client, start(client, True)) == "/#linkedin-unlinked"


def test_isolated_and_bound(client, signup, provider):
    signup[0]("first")
    provider["aud"] = "other"
    assert complete(client, start(client)) == "/#linkedin/error"
    provider["aud"] = "local-client"
    assert complete(client, start(client)) == "/#linkedin/connected"
    state = start(client)
    browser = client.cookies.get("li_browser")
    signup[0]("second")
    client.cookies.set("li_browser", browser, domain="testserver.local", path="/")
    assert complete(client, state) == "/#linkedin/error"
    assert not client.get("/api/linkedin/profile").json()["linked"]
    assert complete(client, start(client)) == "/#linkedin/conflict"
    assert not client.get("/api/linkedin/profile").json()["linked"]


def test_manual_jobs_and_outreach(client):
    client.put("/api/profile", json={"name": "Person", "skills": "Python"})
    card = {
        "title": "Developer",
        "company": "Example",
        "location": "Hyderabad",
        "description": "Python and SQL. Remote.",
        "url": "https://in.linkedin.com/jobs/view/developer-123456?trk=example",
    }
    assert (
        client.post(
            "/api/linkedin/jobs",
            json={**card, "url": "https://example.org/jobs/view/123"},
        ).status_code
        == 400
    )
    r = client.post("/api/linkedin/jobs", json=card).json()
    assert (
        r["saved"]
        and r["source"] == "LinkedIn"
        and r["status"] == "unverified"
        and "SQL" in r["match"]["missing"]
    )
    assert (
        client.post(
            "/api/linkedin/jobs",
            json={
                **card,
                "url": "https://www.linkedin.com/jobs/search/?currentJobId=123456",
            },
        ).json()["id"]
        == r["id"]
    )
    person = dict(
        name="Priya Rao",
        company="Example",
        job_id=r["id"],
        url="https://www.linkedin.com/in/pri-example?test",
    )
    draft = client.post("/api/linkedin/outreach", json=person).json()
    assert (
        "Python" in draft["message"]
        and "Priya" in draft["message"]
        and draft["length"] <= 200
    )
    path = "/api/linkedin/invitations"
    assert client.post(path, json={**person, "message": "x" * 201}).status_code == 422
    assert (
        client.post(
            path,
            json={
                **person,
                "url": "https://linkedin.com.example.org/in/no",
                "message": "hi",
            },
        ).status_code
        == 400
    )
    for job in (r["id"], None):
        row = client.post(
            path, json={**person, "job_id": job, "message": "Hello Priya!"}
        ).json()
        assert row["state"] == "Pending" and row["url"].endswith("/in/pri-example")
        mark = "/api/queue/" + row["record_id"] + "/sent"
        assert client.post(mark, json={}).json()["state"] == "Sent"
        assert client.post(mark, json={}).status_code == 400
    assert client.get("/api/statistics").json()["sent"] == 2


def test_linkedin_mfa(client, signup, provider):
    import pyotp

    cred = signup[0]("mfa")
    assert complete(client, start(client)) == "/#linkedin/connected"
    data = {"password": cred["password"]}
    setup = client.post("/api/auth/security/enroll", json=data).json()
    recovery = client.post(
        "/api/auth/security/activate",
        json={
            **data,
            "setup": setup["setup"],
            "code": pyotp.TOTP(setup["secret"]).now(),
        },
    ).json()["recovery"]
    client.post("/api/logout", json={})
    assert complete(client, start(client, True)) == "/#linkedin-login"
    assert client.post("/api/auth/linkedin/finish", json={}).status_code == 401
    assert client.post(
        "/api/auth/linkedin/finish", json={"code": recovery[0]}
    ).is_success
    assert client.get("/api/auth/me").json()["totp"]


def test_profile_errors(client, signup, provider, monkeypatch):
    signup[0]("errors")
    assert complete(client, start(client)) == "/#linkedin/connected"
    provider["status"] = 429
    assert client.post("/api/linkedin/refresh", json={}).status_code == 502
    assert client.get("/api/linkedin/profile").json()["profile"]["name"] == "A Person"
    monkeypatch.setattr(li, "stamp", lambda: int(time.time()) + 4000)
    assert client.get("/api/linkedin/profile").json()["expired"]
    with Session.begin() as db:
        assert db.query(LinkedIdentity).one().grant == ""
