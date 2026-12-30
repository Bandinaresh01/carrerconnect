"""Public ATS feeds and authorized discovery APIs."""

import httpx

from ...config import settings
from .. import boards


def fetch(source, query, location):
    if source != "adzuna":
        yield from boards.read_board(source)
        return
    r = httpx.get(
        "https://api.adzuna.com/v1/api/jobs/in/search/1",
        params={
            "app_id": settings.adzuna_id,
            "app_key": settings.adzuna_key,
            "what": query,
            "where": location,
            "results_per_page": 50,
        },
        timeout=15,
    )
    r.raise_for_status()
    for x in r.json()["results"]:
        yield dict(
            company=x["company"]["display_name"],
            title=x["title"],
            location=x["location"]["display_name"],
            description=x["description"],
            url=x["redirect_url"],
            posted=x["created"][:10],
            source=source,
            salary=" – ".join(
                str(x[k]) for k in ("salary_min", "salary_max") if x.get(k)
            ),
        )


SITES = {
    "linkedin.com": "LinkedIn",
    "naukri.com": "Naukri",
    "indeed.com": "Indeed",
    "foundit.in": "Foundit",
    "internshala.com": "Internshala",
    "google.com": "Google Careers",
    "microsoft.com": "Microsoft Careers",
    "amazon.jobs": "Amazon Careers",
}


def source_for(url):
    from urllib.parse import urlsplit

    host = urlsplit(url).hostname or ""
    return next(
        (v for h, v in SITES.items() if host == h or host.endswith("." + h)), "Manual"
    )
