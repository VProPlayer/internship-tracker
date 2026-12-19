import json
import os
import sys
import time
import traceback

from dotenv import load_dotenv

import fetchers
from fetchers import greenhouse, workday, icims, jina, ashby, amazon, phenom, amd, eightfold, lever, orc, smartrecruiters
import diff
import notify

load_dotenv()

FETCHERS = {
    "greenhouse": greenhouse.fetch,
    "workday": workday.fetch,
    "icims": icims.fetch,
    "ashby": ashby.fetch,
    "amazon": amazon.fetch,
    "phenom": phenom.fetch,
    "amd": amd.fetch,
    "eightfold": eightfold.fetch,
    "lever": lever.fetch,
    "smartrecruiters": smartrecruiters.fetch,
    "orc": orc.fetch,
    "custom": jina.fetch,
}

_HERE = os.path.dirname(os.path.abspath(__file__))
COMPANIES_FILE = os.path.join(_HERE, "companies.json")

# Rate limits (HTTP 429) clear after a while, and which Workday tenants get one
# changes from run to run. So every company that failed gets one more try after
# this pause, once all the others are done.
RETRY_COOLDOWN_SECONDS = 90


def fetch_company(company: dict, fetcher) -> tuple[list[dict] | None, str | None]:
    """Run one company's fetcher. Returns (jobs, None) or (None, error message)."""
    try:
        jobs = fetcher(company)
        print(f"[OK] {company['name']}: {len(jobs)} relevant posting(s)")
        return jobs, None
    except Exception as e:
        msg = f"{company['name']}: {e}"
        print(f"[ERROR] {msg}")
        return None, msg


def main():
    with open(COMPANIES_FILE) as f:
        companies = json.load(f)

    all_fetched = []
    errors = []
    failed = []  # (company, fetcher) pairs that raised on the first pass

    for company in companies:
        fetcher_type = company.get("type")
        fetcher = FETCHERS.get(fetcher_type)

        if not fetcher:
            msg = f"{company['name']}: unknown type '{fetcher_type}'"
            print(f"[SKIP] {msg}")
            errors.append(msg)
            continue

        jobs, _ = fetch_company(company, fetcher)
        if jobs is None:
            failed.append((company, fetcher))
        else:
            all_fetched.extend(jobs)

        # Truncation is not an exception — the fetcher still returned real jobs —
        # but it means postings were missed, so it has to reach the failure email.
        errors.extend(fetchers.drain_truncations())

    fetch_failures = 0  # companies that still failed after the second try
    if failed:
        print(
            f"\nRetrying {len(failed)} failed company/companies "
            f"after {RETRY_COOLDOWN_SECONDS}s..."
        )
        time.sleep(RETRY_COOLDOWN_SECONDS)
        for company, fetcher in failed:
            jobs, msg = fetch_company(company, fetcher)
            if jobs is None:
                errors.append(msg)
                fetch_failures += 1
            else:
                all_fetched.extend(jobs)
            errors.extend(fetchers.drain_truncations())

    ledger = diff.load_ledger()
    new_jobs = diff.reconcile(ledger, all_fetched)
    print(f"\n{len(new_jobs)} new job(s) found.")

    if new_jobs:
        # Persist only after a successful send, so a mail failure leaves the jobs
        # unrecorded and they re-notify next run rather than being lost silently.
        notify.send_success(new_jobs)
        diff.mark_notified(ledger, [j["id"] for j in new_jobs])

    diff.save_ledger(ledger)

    if errors:
        print(f"\n{len(errors)} company/companies had errors:")
        for e in errors:
            print(f"  - {e}")
            # Surface each one as an annotation on the run summary page.
            print(f"::warning::{e}")

        # Per-company errors are warnings: the other companies were fetched, the
        # digest went out and the ledger was saved, so the run did its job. They
        # go to the maintainer by email instead of turning the whole run red.
        try:
            notify.send_warnings(errors)
        except Exception as notify_err:
            print(f"Failed to send warnings email: {notify_err}")

    # Fail the run only when nothing could be fetched at all, which points at a
    # problem in the tracker itself (network, dependencies) rather than one site.
    if companies and fetch_failures == len(companies):
        print("\nEvery company fetch failed.")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        error_msg = traceback.format_exc()
        print(f"Fatal error:\n{error_msg}")
        try:
            notify.send_failure(error_msg)
        except Exception as notify_err:
            print(f"Also failed to send failure email: {notify_err}")
        sys.exit(1)
