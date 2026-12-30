"""Exercise the production build against an isolated, temporary SQLite database."""

import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path

import httpx
from docx import Document
from playwright.sync_api import sync_playwright

if (
    os.getenv("CC_SECRET_ID")
    or os.getenv("CC_SECRETS_DIR")
    or os.getenv("PRODUCTION", "").lower() in {"1", "yes", "true"}
):
    raise SystemExit(
        "Run this check in a separate development environment without managed secrets."
    )


def run(base, token, outbox):
    with sync_playwright() as p:
        b = p.chromium.launch(
            executable_path=shutil.which("chromium"), args=["--no-sandbox"]
        )
        page = b.new_page(
            viewport={"width": 1366, "height": 940},
            permissions=["clipboard-read", "clipboard-write"],
        )
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{base}")

        def click(t):
            page.get_by_role("button", name=t, exact=True).first.click(timeout=30000)

        from email import policy
        from email.parser import BytesParser

        click("Create account")
        email = "member@example.org"
        password = secrets.token_urlsafe(24)
        page.locator("input[name=email]").fill(email)
        page.locator("input[name=password]").fill(password)
        click("Create account")
        page.get_by_text("Check your email", exact=False).wait_for()
        message = BytesParser(policy=policy.default).parsebytes(
            next(outbox.glob("*.eml")).read_bytes()
        )
        link = message.get_content().strip().splitlines()[-1]
        assert link.startswith(base + "/#verify/")
        page.goto("about:blank")
        page.goto(link)
        click("Verify email")
        page.get_by_text("Done. Sign in", exact=False).wait_for()
        page.locator("input[name=email]").fill(email)
        page.locator("input[name=password]").fill(password)
        click("Sign in")
        click("Security Settings")
        page.get_by_text("Personal API access").wait_for()
        click("Account Settings")
        page.on("dialog", lambda dialog: dialog.accept())
        click("Sign out on all devices")
        click("Owner token")
        page.locator("input[type=password]").fill(token)
        click("Open workspace")
        click("My Profile")
        doc = Document()
        for s in [
            "Test Student",
            "test@example.org",
            "Education: B.Tech",
            "Skills: Python, Git, SQL",
            "Projects: SQL app",
        ]:
            doc.add_paragraph(s)
        buf = BytesIO()
        doc.save(buf)
        page.locator("[type=file]").set_input_files(
            {
                "name": "test.docx",
                "mimeType": "application/octet-stream",
                "buffer": buf.getvalue(),
            }
        )
        page.get_by_text("Master file", exact=False).wait_for(timeout=30000)
        click("Job Discovery")
        click("Add job")
        for k, v in dict(
            title="Python Developer",
            company="Example",
            location="Hyderabad",
            description="Entry level. Python Git SQL",
        ).items():
            page.locator(f"[name={k}]").fill(v)
        page.locator(".dialog .primary").click()
        click("Tailor resume")
        click("Generate resume")
        with page.expect_download(timeout=60000) as dl:
            page.get_by_text("Download PDF").click()
        assert Path(dl.value.path()).read_bytes().startswith(b"%PDF")
        click("My Connections")
        page.locator("[type=file]").set_input_files(
            {
                "name": "Connections.csv",
                "mimeType": "text/csv",
                "buffer": b"First Name,Last Name,Company,Position,URL\nPriya,Rao,Example,Engineer,https://www.linkedin.com/in/example",
            }
        )
        click("View jobs")
        click("Generate message")
        click("Copy message")
        assert "Priya" in page.evaluate("navigator.clipboard.readText()")
        assert (
            page.locator("a", has_text="Open LinkedIn profile").get_attribute("href")
            == "https://www.linkedin.com/in/example"
        )
        click("Regenerate message")
        page.wait_for_timeout(900)
        click("Copy message")
        prepared = page.evaluate("navigator.clipboard.readText()")
        click("Add to queue")
        page.get_by_text(prepared, exact=True).wait_for()
        click("Mark as sent")
        page.get_by_text("Priya Rao · Example · Sent").wait_for()
        click("Application Tracker")
        click("Track job")
        page.locator("select[name=status]").select_option("Applied")
        page.locator("select[name=resume]").select_option(index=1)
        click("Save status")
        page.locator(".track").wait_for()
        assert "Applied" in page.locator(".track").inner_text()
        click("Dashboard")
        click("Connect LinkedIn")
        page.get_by_text("LinkedIn sign-in needs server setup.", exact=False).wait_for()
        page.get_by_placeholder("Python developer", exact=True).fill("Python Developer")
        page.get_by_placeholder("Python, SQL", exact=True).fill("SQL")
        page.get_by_placeholder("Hyderabad", exact=True).fill("Hyderabad")
        page.get_by_placeholder("Employer name", exact=True).fill("Example")
        page.get_by_label("Experience level").select_option("2")
        page.get_by_label("Workplace").select_option("2")
        from urllib.parse import parse_qs, urlsplit

        search = urlsplit(
            page.get_by_role("link", name="Search on LinkedIn").get_attribute("href")
        )
        assert search.hostname == "www.linkedin.com"
        assert parse_qs(search.query) == {
            "keywords": ["Python Developer SQL Example"],
            "location": ["Hyderabad"],
            "f_E": ["2"],
            "f_WT": ["2"],
        }
        for k, v in dict(
            title="Python Developer",
            company="Example",
            location="Hyderabad",
            url="https://www.linkedin.com/jobs/view/123456/",
            description="Python SQL Kubernetes",
        ).items():
            page.locator(f".li-page [name={k}]").fill(v)
        click("Save job")
        page.get_by_role("link", name="View job on LinkedIn").wait_for()
        click("AI Job Recommendations")
        page.get_by_text("Kubernetes", exact=False).first.wait_for()
        click("Find recruiters")
        page.get_by_label("Recipient name").fill("Alex")
        page.get_by_label("LinkedIn profile URL").fill(
            "https://www.linkedin.com/in/alex-example/"
        )
        click("Generate message")
        page.get_by_role("button", name="Add to connection requests").wait_for()
        assert "Python" in page.locator(".li-page textarea").input_value()
        page.locator(".li-page textarea").fill("Hello Alex, could we connect?")
        click("Add to connection requests")
        handoff = page.get_by_role("link", name="Send Connection Request")
        assert (
            handoff.get_attribute("href") == "https://www.linkedin.com/in/alex-example"
        )
        click("Mark as sent")
        handoff.wait_for(state="detached")
        click("Companies")
        click("Company intelligence")
        page.get_by_text("Ranked openings").wait_for()
        page.get_by_text("Edit contact evidence").first.click()
        page.get_by_label("Known domain or skills").fill("Python, SQL")
        page.get_by_label("Known years of experience").fill("4")
        click("Save evidence")
        page.get_by_text("4 years reported", exact=False).first.wait_for()
        page.get_by_role("checkbox").first.check()
        page.get_by_role("button", name="Prepare drafts").click()
        area = page.get_by_label("Review personal note")
        prior = area.input_value()
        click("Regenerate message")
        page.wait_for_function(
            "(prior) => document.querySelector('textarea').value !== prior", arg=prior
        )
        area.fill("x" * 201)
        assert page.get_by_role("button", name="Reviewed · mark ready").is_disabled()
        note = "Hello! Could you refer me for this position?"
        area.fill(note)
        click("Reviewed · mark ready")
        row = page.locator("article").filter(has_text=note)
        row.get_by_role("button", name="Mark as sent").click()
        row.get_by_role("button", name="Confirm accepted").click()
        row.get_by_text("Priya Rao · Example · Accepted").wait_for()
        click("LinkedIn")
        page.get_by_role(
            "button", name="Company intelligence", exact=True
        ).first.wait_for()
        page.get_by_placeholder("All companies").fill("Unknown")
        page.get_by_text("No matching openings.", exact=False).wait_for()
        click("Reset filters")
        for width in [390, 1100]:
            page.set_viewport_size(dict(width=width, height=900))
            for title in [
                "Find Jobs",
                "Find Recruiters",
                "Find Connections",
                "Connection Requests",
                "Saved Jobs",
                "AI Job Recommendations",
            ]:
                page.locator(".li-page .tabs").get_by_role(
                    "button", name=title, exact=True
                ).click()
                page.wait_for_timeout(90)
                if page.evaluate("document.body.scrollWidth>innerWidth"):
                    errors.append([width, title])
        for w in [390, 1100]:
            page.set_viewport_size(dict(width=w, height=900))
            for route in [
                "dashboard",
                "profile",
                "jobs",
                "companies",
                "company/1",
                "details/1",
                "resumes/1",
                "connections",
                "referrals/1",
                "tracker",
                "integrations",
                "queue",
                "links",
                "account",
                "security",
            ]:
                page.goto(f"{base}/#" + route)
                page.wait_for_timeout(180)
                if page.evaluate("document.body.scrollWidth>innerWidth"):
                    errors.append([w, route])
        assert not errors, errors
        print("Passed private browser journey and viewport checks")


if __name__ == "__main__":
    if not Path("frontend/dist/index.html").is_file():
        raise SystemExit("Build the frontend first")
    import base64

    with tempfile.TemporaryDirectory() as temp:
        token = secrets.token_urlsafe(32)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = dict(
            os.environ,
            DATABASE_URL=f"sqlite:///{temp}/browser.db",
            APP_TOKEN=token,
            MCP_TOKEN=secrets.token_urlsafe(32),
            TOKEN_KEY=base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
            BASE_URL=base,
            LOCAL_OUTBOX=temp,
            MCP_ISSUER="",
            LINKEDIN_CLIENT_ID="",
            LINKEDIN_CLIENT_SECRET="",
            LINKEDIN_REDIRECT_URI="",
            GOOGLE_CLIENT_ID="",
            GOOGLE_CLIENT_SECRET="",
            AI_PROVIDER="local",
            DEMO="false",
            IMAP_HOST="",
            REDIS_URL="",
            SMTP_HOST="",
            REGISTRATION="true",
            PRODUCTION="false",
            CLAMD_SOCKET="",
        )
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
        )
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app.main:app",
                "--port",
                str(port),
                "--no-access-log",
            ],
            env=env,
        )
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError("Startup failed")
                try:
                    if httpx.get(base + "/health").is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.5)
            run(base, token, Path(temp))
        finally:
            process.terminate()
            process.wait(timeout=30)
