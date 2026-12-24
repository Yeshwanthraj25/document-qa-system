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
from src.utils.job_pagination import iter_page_numbers

logger = logging.getLogger(__name__)


class FresherOffCampusClient:
    """Read posts from the FresherOffCampus WordPress REST API."""

    source = "fresheroffcampus"

    def __init__(self) -> None:
        self.base_url = settings.FRESHEROFFCAMPUS_BASE_URL.rstrip("/")
        self.timeout = settings.JOBS_TIMEOUT_SECONDS
        self.max_text_chars = settings.JOBS_MAX_TEXT_CHARS

    async def iter_pages(self, max_pages: int | None = None) -> AsyncIterator[list[RawJob]]:
        params = {
            "per_page": min(settings.JOBS_PER_PAGE, 100),
            "orderby": "date",
            "order": "desc",
            "_fields": "id,date_gmt,link,title,content",
        }
        endpoint = f"{self.base_url}/wp-json/wp/v2/posts"
        headers = {"User-Agent": "Mozilla/5.0 (compatible; personal-job-alerts/1.0)"}
        async with httpx.AsyncClient(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
            async for page in iter_page_numbers(max_pages):
                try:
                    response = await client.get(endpoint, params={**params, "page": page})
                    if response.status_code == 400 and page > 1:
                        try:
                            if response.json().get("code") == "rest_post_invalid_page_number":
                                return
                        except (ValueError, AttributeError):
                            pass
                    response.raise_for_status()
                    posts = response.json()
                except (httpx.HTTPError, ValueError) as exc:
                    raise JobSourceError(f"Failed to fetch FresherOffCampus page {page}: {exc}") from exc
                if not isinstance(posts, list):
                    raise JobSourceError(f"Unexpected FresherOffCampus response on page {page}")
                jobs = []
                for post in posts:
                    try:
                        jobs.append(self._to_job(post))
                    except (KeyError, ValueError, TypeError, AttributeError) as exc:
                        logger.warning("Skipping malformed FresherOffCampus post: %s", exc)
                if jobs:
                    yield jobs
                try:
                    total_pages = int(response.headers["X-WP-TotalPages"])
                except (KeyError, ValueError):
                    total_pages = None
                if (total_pages is not None and page >= total_pages) or len(posts) < params["per_page"]:
                    return

    def _to_job(self, post: dict) -> RawJob:
        link = post["link"].split("#", 1)[0].rstrip("/")
        title = BeautifulSoup(post["title"]["rendered"], "html.parser").get_text(" ", strip=True)
        body = BeautifulSoup(post["content"]["rendered"], "html.parser")
        text = " ".join(body.get_text(" ", strip=True).split())[:self.max_text_chars]
        links = []
        for anchor in body.select("a[href]"):
            href = urljoin(link + "/", anchor["href"])
            label = " ".join(anchor.get_text(" ", strip=True).split())
            if label and href.startswith(("http://", "https://", "mailto:")):
                links.append(f"- {label}: {href}")
        if links:
            text += "\n\nLinks found in the source post (label: destination):\n" + "\n".join(links)
        posted_at = datetime.fromisoformat(post["date_gmt"].replace("Z", "+00:00"))
        if posted_at.tzinfo is None:
            posted_at = posted_at.replace(tzinfo=timezone.utc)
        # Keep the URL-derived ID used by the previous HTML client.
        source_id = int.from_bytes(hashlib.sha256(link.encode()).digest()[:8], "big") % (2**63 - 1)
        return RawJob(id=source_id, source=self.source, title=title, link=link, posted_at=posted_at.astimezone(timezone.utc), text=text)
