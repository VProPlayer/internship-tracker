"""Dry API test for the test branch only: real fetchers, no email, no ledger, no secrets."""
import json
import os

os.environ.setdefault("RECIPIENT_EMAIL", "unused@example.com")

import fetchers
import main

companies = json.load(open(main.COMPANIES_FILE))
ok, blocked, errors, skipped = [], [], [], []
for c in companies:
    if c["type"] == "custom":
        skipped.append(c["name"])  # needs Jina + Gemini keys
        continue
    try:
        jobs = main.FETCHERS[c["type"]](c)
        ok.append(f"{c['name']}: {len(jobs)}")
        print(f"[OK] {c['name']}: {len(jobs)}")
    except fetchers.BotCheckBlocked as e:
        blocked.append(c["name"]); print(f"[SKIP] {e}")
    except Exception as e:
        errors.append(f"{c['name']}: {e}"); print(f"[ERROR] {c['name']}: {e}")
    for t in fetchers.drain_truncations():
        errors.append(t); print(f"[WARN] {t}")

print(f"\nDRY RESULT: {len(ok)} ok, {len(blocked)} bot-check skipped, {len(errors)} errors, {len(skipped)} custom skipped")
print("Digest line would be:", "Not checked today (the site blocked automated access): " + ", ".join(blocked) if blocked else "(none)")
print("Warnings email would list:", errors or "(nothing, no email)")

# Raw count check: did Microsoft's API return postings at all with this User-Agent?
for c in companies:
    if c["type"] == "phenom":
        r = fetchers.http_get(c["api_base"].rstrip("/") + "/api/pcsx/search",
                              params={"domain": c["domain"], "query": "intern", "location": "United States", "start": 0, "num": 100})
        d = r.json().get("data", {})
        print(f"RAW {c['name']}: count={d.get('count')} positions_on_page={len(d.get('positions', []))} "
              f"titles={[p.get('name') for p in d.get('positions', [])][:8]}")
