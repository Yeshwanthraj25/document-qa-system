import html
import logging
import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup
from src.settings import settings
from src.utils.exceptions.custom_exceptions import JobSourceError
from src.models.dto.input_dto import RawJob

log = logging.getLogger(__name__)


class JobSourceClient:
    """Fetches job posts from jobviareferral.com via the WordPress REST API."""

    def __init__(self):
        self.base_url = settings.JOBS_BASE_URL
        self.category_id = settings.JOBS_CATEGORY_ID
        self.per_page = settings.JOBS_PER_PAGE
        self.max_pages = settings.JOBS_MAX_PAGES
        self.page_delay_seconds = settings.JOBS_PAGE_DELAY_SECONDS
        self.timeout = settings.JOBS_TIMEOUT_SECONDS
        self.max_text_chars = settings.JOBS_MAX_TEXT_CHARS

    async def iter_pages(
        self,
        after: datetime | None = None,
        max_pages: int | None = None,
    ) -> AsyncIterator[list[RawJob]]:
        """Yield posts page by page, newest first, within the configured cap."""
        page_limit = self.max_pages if max_pages is None else min(max_pages, self.max_pages)
        if page_limit <= 0:
            return

        params = {
            "categories": self.category_id,
            "per_page": self.per_page,
            "orderby": "date",
            "order": "desc",
            "_fields": "id,date_gmt,link,title,content",
        }
        if after is not None:
            params["after"] = after.astimezone(timezone.utc).isoformat(timespec="seconds")

        headers = {"User-Agent": "Mozilla/5.0 (personal job-search script)"}

        total_pages: int | None = None
        endpoint = f"{self.base_url}/wp-json/wp/v2/posts"
        async with httpx.AsyncClient(
            timeout=self.timeout,
            headers=headers,
        ) as client:
            for page_number in range(1, page_limit + 1):
                params["page"] = page_number
                try:
                    resp = await client.get(endpoint, params=params)
                except httpx.HTTPError as exc:
                    raise JobSourceError(
                        f"Failed to fetch jobs page {page_number}: {exc}"
                    ) from exc

                if resp.status_code == 400:
                    try:
                        error_body = resp.json()
                    except ValueError:
                        error_body = {}
                    if (
                        isinstance(error_body, dict)
                        and error_body.get("code") == "rest_post_invalid_page_number"
                    ):
                        return

                try:
                    resp.raise_for_status()
                    posts = resp.json()
                except (httpx.HTTPError, ValueError) as exc:
                    raise JobSourceError(
                        f"Failed to fetch jobs page {page_number}: {exc}"
                    ) from exc

                if not isinstance(posts, list):
                    raise JobSourceError(
                        f"Unexpected response for jobs page {page_number}: expected a list"
                    )

                if total_pages is None:
                    total_pages_header = resp.headers.get("X-WP-TotalPages")
                    if total_pages_header is not None:
                        try:
                            total_pages = int(total_pages_header)
                        except ValueError:
                            log.warning(
                                "Ignoring invalid X-WP-TotalPages header: %r",
                                total_pages_header,
                            )

                jobs = []
                for post in posts:
                    try:
                        jobs.append(self._to_clean_job(post))
                    except (KeyError, ValueError, TypeError) as exc:
                        log.warning("Skipping malformed post %s: %s", post.get("id"), exc)

                if posts:
                    yield jobs

                # The header avoids querying beyond the end; short pages also
                # provide a stop signal when the header is missing.
                if page_number >= (total_pages or page_limit) or len(posts) < self.per_page:
                    return

                if page_number < page_limit and self.page_delay_seconds > 0:
                    await asyncio.sleep(self.page_delay_seconds)

    def _to_clean_job(self, post: dict) -> RawJob:
        title = html.unescape(post["title"]["rendered"]).strip()

        soup = BeautifulSoup(post["content"]["rendered"], "html.parser")
        text = soup.get_text(separator=" ", strip=True)
        text = " ".join(text.split())[: self.max_text_chars]

        source_links = []
        for anchor in soup.find_all("a", href=True):
            href = html.unescape(anchor["href"]).strip()
            label = " ".join(anchor.get_text(" ", strip=True).split())
            if href.startswith(("http://", "https://", "mailto:")):
                source_links.append(f"- {label or 'Link'}: {href}")
        if source_links:
            text += "\n\nLinks found in the source post (label: destination):\n"
            text += "\n".join(source_links)

        # date_gmt has no timezone suffix, so mark it as UTC explicitly
        posted_at = datetime.fromisoformat(post["date_gmt"]).replace(tzinfo=timezone.utc)

        return RawJob(
            id=post["id"],
            title=title,
            link=post["link"],
            posted_at=posted_at,
            text=text,
        )
