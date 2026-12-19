"""Dry API test for the test branch only: real fetchers, no email, no ledger, no secrets."""
import json
import os
import time

os.environ.setdefault("RECIPIENT_EMAIL", "unused@example.com")

import fetchers
import main

companies = json.load(open(main.COMPANIES_FILE))
ok, failed, skipped = [], [], []
for c in companies:
    if c["type"] == "custom":
        skipped.append(c["name"])  # needs Jina + Gemini keys
        continue
    jobs, msg = main.fetch_company(c, main.FETCHERS[c["type"]])
    for t in fetchers.drain_truncations():
        print(f"::warning::truncated {t}")
    (ok if jobs is not None else failed).append(c)

second_ok, final_fail = [], []
if failed:
    print(f"\nRetrying {len(failed)} after {main.RETRY_COOLDOWN_SECONDS}s: {[c['name'] for c in failed]}")
    time.sleep(main.RETRY_COOLDOWN_SECONDS)
    for c in failed:
        jobs, msg = main.fetch_company(c, main.FETCHERS[c["type"]])
        (second_ok if jobs is not None else final_fail).append(msg or c["name"])

print(f"\nDRY RESULT: {len(ok)} ok first pass, {len(failed)} failed first pass, "
      f"{len(second_ok)} recovered on second pass, {len(final_fail)} still failing, "
      f"{len(skipped)} skipped (custom)")
for m in final_fail:
    print(f"::warning::STILL FAILING {m}")
