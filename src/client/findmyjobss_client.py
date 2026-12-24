import hashlib
import logging
import re
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from src.models.dto.input_dto import RawJob
from src.utils.job_pagination import iter_page_numbers
from src.settings import settings
from src.utils.exceptions.custom_exceptions import JobSourceError

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))


def parse_listings(html: str, base_url: str) -> tuple[list[RawJob], bool]:
    """Read listing metadata and the next-page flag from the same HTML."""
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for article in soup.select("article.post"):
        anchor = article.select_one(".entry-title a[href]")
        published = article.select_one('[itemprop="datePublished"]')
        post_id = re.fullmatch(r"post-(\d+)", article.get("id", ""))
        if not anchor or not published:
            continue
        link = urljoin(base_url, anchor["href"])
        if urlparse(link).hostname != urlparse(base_url).hostname:
            continue
        title = " ".join(anchor.get_text(" ", strip=True).split())
        if not title:
            continue
        try:
            published_at = datetime.strptime(published.get_text(strip=True), "%B %d, %Y").replace(tzinfo=IST)
        except ValueError:
            logger.warning("Skipping FindMyJobss listing with unrecognized date: %s", link)
            continue
        source_id = int(post_id.group(1)) if post_id else int.from_bytes(
            hashlib.sha256(link.encode()).digest()[:8], "big"
        ) % (2**63 - 1)
        jobs.append(RawJob(
            id=source_id,
            source="findmyjobss",
            title=title,
            link=link,
            posted_at=published_at.astimezone(timezone.utc),
            text=title,
        ))
    return jobs, soup.select_one("a.next.page-numbers") is not None


class FindMyJobssClient:
    """Read the public latest-jobs archive using listing metadata only."""

    source = "findmyjobss"
    stop_at_existing = False

    async def iter_pages(self, max_pages: int | None = None) -> AsyncIterator[list[RawJob]]:
        limit = settings.JOBS_MAX_PAGES if max_pages is None else min(max_pages, settings.JOBS_MAX_PAGES)
        base = settings.FINDMYJOBSS_BASE_URL.rstrip("/")
        headers = {"User-Agent": "personal-job-alerts/1.0"}
        async with httpx.AsyncClient(timeout=settings.JOBS_TIMEOUT_SECONDS, headers=headers, follow_redirects=True) as client:
            async for page in iter_page_numbers(limit):
                url = f"{base}/category/latest-jobs/" if page == 1 else f"{base}/category/latest-jobs/page/{page}/"
                try:
                    response = await client.get(url)
                    if response.status_code == 404 and page > 1:
                        return
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise JobSourceError(f"Failed to fetch FindMyJobss page {page}: {exc}") from exc
                jobs, has_next_page = parse_listings(response.text, base)
                if jobs:
                    yield jobs
                if not has_next_page:
                    return
