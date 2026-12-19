"""Test-branch only: show exactly how Workday answers each kind of request."""
import time
import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TENANTS = [("redhat", "wd5", "Jobs"), ("sierraspace", "wd1", "Sierra_Space_External_Career_Site"),
           ("db", "wd3", "DBWebsite"), ("nvidia", "wd5", "NVIDIAExternalCareerSite")]
PAYLOAD = {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": "intern"}

def show(label, r):
    h = r.headers
    keys = [k for k in h if k.lower() in ("server", "retry-after", "cf-ray", "cf-mitigated", "x-ratelimit-limit",
            "x-ratelimit-remaining", "x-ratelimit-reset", "content-type", "x-wd-request-id", "akamai-grn")]
    print(f"{label}: {r.status_code} | " + " ; ".join(f"{k}={h[k]}" for k in keys))
    print(f"    cookies={sorted(r.cookies.keys())} body={r.text[:220]!r}")

for tenant, pod, site in TENANTS:
    origin = f"https://{tenant}.{pod}.myworkdayjobs.com"
    api = f"{origin}/wday/cxs/{tenant}/{site}/jobs"
    print(f"\n===== {tenant}")
    try:
        show("A bare python-requests POST", requests.post(api, json=PAYLOAD, timeout=20))
        time.sleep(3)
        show("B browser UA POST", requests.post(api, json=PAYLOAD, timeout=20,
             headers={"User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json"}))
        time.sleep(3)
        show("C browser UA + Origin/Referer POST", requests.post(api, json=PAYLOAD, timeout=20,
             headers={"User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
                      "Accept-Language": "en-US", "Origin": origin, "Referer": f"{origin}/en-US/{site}"}))
        time.sleep(3)
        s = requests.Session(); s.headers["User-Agent"] = UA
        page = s.get(f"{origin}/en-US/{site}", timeout=20)
        show("D1 GET careers page", page)
        time.sleep(2)
        show("D2 POST with page cookies", s.post(api, json=PAYLOAD, timeout=20,
             headers={"Accept": "application/json", "Content-Type": "application/json",
                      "Origin": origin, "Referer": f"{origin}/en-US/{site}",
                      "X-CALYPSO-CSRF-TOKEN": s.cookies.get("CALYPSO_CSRF_TOKEN", "")}))
    except Exception as e:
        print("  exception:", e)
    time.sleep(5)
