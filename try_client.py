# try_client.py (project root)
import asyncio
import argparse
import sys
from datetime import datetime, timedelta, timezone

from src.client.job_client import JobSourceClient


async def main(max_pages: int, after_days: int | None):
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=after_days)
        if after_days is not None
        else None
    )
    page_number = 0
    fetched_jobs = []
    async for jobs in JobSourceClient().iter_pages(after=cutoff, max_pages=max_pages):
        page_number += 1
        fetched_jobs.extend(jobs)
        first_title = jobs[0].title if jobs else "<no valid posts>"
        print(f"page {page_number}: {len(jobs)} jobs | first: {first_title}")
    if cutoff is not None:
        older_jobs = [job for job in fetched_jobs if job.posted_at <= cutoff]
        print(
            f"cutoff check: {len(fetched_jobs)} posts returned; "
            f"{len(older_jobs)} at or before {cutoff.isoformat()}"
        )
        if older_jobs:
            raise SystemExit("WordPress returned posts outside the requested after cutoff")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch job listings page by page.")
    parser.add_argument("--max-pages", type=int, default=3)
    parser.add_argument("--after-days", type=int)
    args = parser.parse_args()
    asyncio.run(main(args.max_pages, args.after_days))
