import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from fetchers import USER_AGENT, is_relevant, is_us_location, labeled_errors, make_id, offset_paginate

BASE_URL = "https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"

HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
}

MAX_PAGES = 20
LIMIT = 20
# Pause before each request, pages and companies alike, to stay polite.
REQUEST_DELAY_SECONDS = 2

# Since Nov 2026 Cloudflare in front of Workday answers many requests from GitHub's
# runners with HTTP 429 and `cf-mitigated: challenge`. That is a bot check, not a
# rate limit: the 429 response sets a `__cf_bm` cookie, and the next request that
# sends the cookie back gets through. The shared session's retries happen inside
# urllib3, which never stores cookies, so they all hit the check again. Here the
# retries happen at the requests level, so the cookie from each 429 is kept.
CHALLENGE_RETRIES = 4
CHALLENGE_WAIT_SECONDS = 3


def _new_session() -> requests.Session:
    """A fresh cookie jar per company; urllib3 retries only server errors."""
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    retry = Retry(
        total=3,
        backoff_factor=2,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
    )
    s.mount("https://", HTTPAdapter(max_retries=retry))
    return s


def _post(session: requests.Session, url: str, **kwargs) -> requests.Response:
    """POST, sending back Cloudflare's cookie after each challenge (429)."""
    for attempt in range(CHALLENGE_RETRIES + 1):
        resp = session.post(url, timeout=20, **kwargs)
        if resp.status_code != 429 or attempt == CHALLENGE_RETRIES:
            break
        time.sleep(CHALLENGE_WAIT_SECONDS * (attempt + 1))
    resp.raise_for_status()
    return resp


def fetch(company: dict) -> list[dict]:
    tenant = company["tenant"]
    site = company["site"]
    host = company.get("host", "wd5")  # Workday pod, e.g. wd1/wd5; defaults to wd5
    url = BASE_URL.format(tenant=tenant, site=site, host=host)
    origin = f"https://{tenant}.{host}.myworkdayjobs.com"
    careers_page = f"{origin}/en-US/{site}"
    # Send what Workday's own careers page sends with its API calls.
    headers = {
        **HEADERS,
        "Accept-Language": "en-US",
        "Origin": origin,
        "Referer": careers_page,
    }
    session = _new_session()
    # Open the careers page first, as a browser would, to collect Workday's and
    # Cloudflare's cookies. Its status does not matter: even a 429 sets the cookie.
    try:
        session.get(careers_page, timeout=20)
    except requests.RequestException:
        pass
    jobs = []

    def fetch_page(offset: int) -> tuple[list, int]:
        payload = {
            "appliedFacets": {},
            "limit": LIMIT,
            "offset": offset,
            "searchText": "intern",
        }
        time.sleep(REQUEST_DELAY_SECONDS)
        with labeled_errors("Workday", company["name"]):
            resp = _post(session, url, json=payload, headers=headers)
        data = resp.json()
        return data.get("jobPostings", []), data.get("total", 0)

    for postings in offset_paginate(fetch_page, LIMIT, MAX_PAGES, company["name"]):
        for job in postings:
            title = job.get("title", "")
            if not is_relevant(title):
                continue

            external_path = job.get("externalPath", "")
            job_id = external_path.split("/")[-1]
            job_url = f"https://{host}.myworkdayjobs.com{external_path}" if external_path else ""
            location = job.get("locationsText", "")

            if not is_us_location(location):
                continue

            jobs.append({
                "id": job_id or make_id(company["name"], title, job_url),
                "company": company["name"],
                "title": title,
                "url": job_url,
                "location": location,
            })

    return jobs
