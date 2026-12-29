"""Only query published ATS endpoints. Imported URLs never become arbitrary HTTP targets."""

import email
import email.policy
import html
import imaplib
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup

from ..config import settings

HOSTS = {
    "jobs.lever.co": "lever",
    "job-boards.greenhouse.io": "greenhouse",
    "boards.greenhouse.io": "greenhouse",
    "jobs.ashbyhq.com": "ashby",
}


def identify(url):
    u = urlsplit(url)
    parts = u.path.strip("/").split("/")
    if (
        u.hostname in HOSTS
        and len(parts) >= 2
        and re.fullmatch("[a-zA-Z0-9_-]+", parts[0])
    ):
        return HOSTS[u.hostname] + ":" + parts[0], parts[-1]
    return None, None


def read_board(source):
    kind, org = source.split(":", 1)
    if not re.fullmatch("[a-zA-Z0-9_-]+", org):
        raise ValueError("Invalid board")
    urls = {
        "greenhouse": f"https://boards-api.greenhouse.io/v1/boards/{org}/jobs?content=true",
        "lever": f"https://api.lever.co/v0/postings/{org}?mode=json",
        "ashby": f"https://api.ashbyhq.com/posting-api/job-board/{org}",
    }
    for attempt in range(3):
        try:
            r = httpx.get(urls[kind], timeout=10)
            r.raise_for_status()
            break
        except httpx.HTTPStatusError as e:
            if (
                e.response.status_code < 500
                or attempt == 2
                or "retry-after" in e.response.headers
            ):
                raise
        except httpx.TransportError:
            if attempt == 2:
                raise
        time.sleep(0.4 * 2**attempt)
    raw = r.json()
    for item in raw if kind == "lever" else raw["jobs"]:
        loc = (
            item.get("location")
            or item.get("categories", {}).get("location")
            or "Not listed"
        )
        body = (
            item.get("content")
            or item.get("descriptionHtml")
            or item.get("description")
            or ""
        )
        body += " ".join(x.get("content", "") for x in item.get("lists", []))
        title = item.get("title") or item.get("text")
        posted = (item.get("first_published") or item.get("publishedAt") or "")[:10]
        if not posted and item.get("createdAt") and kind == "lever":
            posted = (
                datetime.fromtimestamp(item["createdAt"] / 1000, timezone.utc)
                .date()
                .isoformat()
            )
        yield dict(
            company=item.get("company_name") or org.title(),
            title=title,
            location=loc["name"] if isinstance(loc, dict) else loc,
            description=BeautifulSoup(html.unescape(body), "html.parser").get_text(
                " ", strip=True
            )[:48000],
            url=item.get("absolute_url") or item.get("hostedUrl") or item.get("jobUrl"),
            posted=posted,
            source=source,
        )


def alerts():
    """Read the last 20 messages in an explicitly configured folder, without marking read."""
    with imaplib.IMAP4_SSL(settings.imap_host, timeout=12) as mail:
        mail.login(settings.imap_user, settings.imap_password)
        if mail.select(settings.imap_folder, readonly=True)[0] != "OK":
            raise ValueError("Check alert folder")
        for mid in mail.search(None, "ALL")[1][0].split()[-20:]:
            msg = email.message_from_bytes(
                mail.fetch(mid, "(BODY.PEEK[]<0.500000>)")[1][0][1],
                policy=email.policy.default,
            )
            for part in msg.walk():
                if part.get_content_type() in {"text/plain", "text/html"}:
                    for url in re.findall(r'https://[^\s"<>]+', part.get_content()):
                        if identify(url)[0]:
                            yield url
