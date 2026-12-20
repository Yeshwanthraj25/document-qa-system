import asyncio
import hashlib
import logging
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from src.models.dto.input_dto import RawJob
from src.settings import settings
from src.utils.exceptions.custom_exceptions import JobSourceError

logger = logging.getLogger(__name__)


class FresherOffCampusClient:
    """Read paginated FresherOffCampus listings and article content."""

    source = "fresheroffcampus"

    def __init__(self) -> None:
        self.base_url = settings.FRESHEROFFCAMPUS_BASE_URL.rstrip("/")
        self.timeout = settings.JOBS_TIMEOUT_SECONDS
        self.delay = settings.JOBS_PAGE_DELAY_SECONDS
        self.max_text_chars = settings.JOBS_MAX_TEXT_CHARS

    async def iter_pages(self, after=None, max_pages: int | None = None) -> AsyncIterator[list[RawJob]]:
        del after  # The archive has no verified server-side date filter.
        page_limit = settings.JOBS_MAX_PAGES if max_pages is None else min(max_pages, settings.JOBS_MAX_PAGES)
        if page_limit < 1:
            return
        headers = {"User-Agent": "Mozilla/5.0 (compatible; personal-job-alerts/1.0)"}
        async with httpx.AsyncClient(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
            seen_urls: set[str] = set()
            for page_number in range(1, page_limit + 1):
                listing_url = self.base_url if page_number == 1 else f"{self.base_url}/page/{page_number}/"
                try:
                    response = await client.get(listing_url)
                    if response.status_code == 404 and page_number > 1:
                        return
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise JobSourceError(f"Failed to fetch FresherOffCampus page {page_number}: {exc}") from exc

                soup = BeautifulSoup(response.text, "html.parser")
                jobs: list[RawJob] = []
                listing_anchors = soup.select("article .entry-title a[href]")
                if not listing_anchors:
                    listing_anchors = soup.select(".post a[href], .type-post a[href], .entry-title a[href]")
                for anchor in listing_anchors:
                    href = urljoin(listing_url, anchor.get("href", "")).split("#", 1)[0].rstrip("/")
                    title = " ".join(anchor.get_text(" ", strip=True).split())
                    if not title or href in seen_urls or not href.startswith(self.base_url):
                        continue
                    if any(part in href.lower() for part in ("/page/", "/category/", "/tag/", "/author/", "/wp-content/")):
                        continue
                    if href == self.base_url or title.lower() in {"apply now", "read more", "latest jobs"}:
                        continue
                    # Ignore sidebar-only job links; keep the main archive's job tiles.
                    if anchor.find_parent("aside") or anchor.find_parent(class_=lambda value: value and "sidebar" in value):
                        continue
                    seen_urls.add(href)
                    try:
                        article_response = await client.get(href)
                        article_response.raise_for_status()
                    except httpx.HTTPError as exc:
                        logger.warning("Skipping inaccessible FresherOffCampus article %s: %s", href, exc)
                        continue
                    article = BeautifulSoup(article_response.text, "html.parser")
                    main = article.select_one("article") or article.select_one("main") or article
                    article_title_node = main.select_one("h1")
                    full_title = " ".join((article_title_node.get_text(" ", strip=True) if article_title_node else title).split())
                    links = []
                    for apply_anchor in main.select("a[href]"):
                        apply_href = urljoin(href, apply_anchor.get("href", ""))
                        label = " ".join(apply_anchor.get_text(" ", strip=True).split())
                        if label and apply_href.startswith(("http://", "https://")):
                            links.append(f"- {label}: {apply_href}")
                    body = main.get_text(" ", strip=True)
                    text = " ".join(body.split())[: self.max_text_chars]
                    if links:
                        text += "\n\nLinks found in the source post (label: destination):\n" + "\n".join(links)
                    posted_at = datetime.now(timezone.utc)
                    published = article.select_one("time[datetime]")
                    if published:
                        raw_date = published.get("datetime")
                        try:
                            posted_at = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                            if posted_at.tzinfo is None:
                                posted_at = posted_at.replace(tzinfo=timezone.utc)
                        except (ValueError, AttributeError):
                            pass
                    source_id = int.from_bytes(hashlib.sha256(href.encode()).digest()[:8], "big") % (2**63 - 1)
                    jobs.append(RawJob(id=source_id, source=self.source, title=full_title, link=href, posted_at=posted_at, text=text))

                if jobs:
                    yield jobs
                if page_number < page_limit and self.delay > 0:
                    await asyncio.sleep(self.delay)
