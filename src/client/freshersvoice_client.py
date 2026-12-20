import asyncio
import hashlib
import logging
import re
from collections.abc import AsyncIterator
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from src.models.dto.input_dto import RawJob
from src.settings import settings
from src.utils.exceptions.custom_exceptions import JobSourceError

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))
CITIES = ("chennai", "bangalore", "hyderabad")


def parse_deadline(value: str, published: date) -> date | None:
    """Resolve a day/month against publication, allowing a year rollover."""
    value = " ".join(value.split()).replace(",", "")
    match = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)(?:\s+(\d{4}))?", value, re.I)
    if not match:
        return None
    day, month, year = match.groups()
    for fmt in ("%d %B %Y", "%d %b %Y"):
        try:
            result = datetime.strptime(f"{day} {month} {year or published.year}", fmt).date()
            if not year and result < published - timedelta(days=30):
                result = result.replace(year=result.year + 1)
            return result
        except ValueError:
            continue
    return None


def listing_rows(html: str, base_url: str) -> list[tuple[str, str, str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for table in soup.select("table"):
        for row in table.select("tr"):
            cells = row.select("td")
            if len(cells) != 3:
                continue
            anchor = cells[0].select_one("a[href]")
            if not anchor:
                continue
            url = urljoin(base_url, anchor["href"]).split("#", 1)[0]
            if urlparse(url).hostname != urlparse(base_url).hostname:
                continue
            company, role, deadline = (cell.get_text(" ", strip=True) for cell in cells)
            if company and role and deadline:
                rows.append((company, role, deadline, url))
    return rows


class FreshersVoiceClient:
    """Read the city tables and their linked articles."""

    source = "freshersvoice"

    async def iter_pages(self, after=None, max_pages: int | None = None) -> AsyncIterator[list[RawJob]]:
        del after
        if max_pages is not None and max_pages < 1:
            return
        base = settings.FRESHERSVOICE_BASE_URL.rstrip("/")
        today = datetime.now(IST).date()
        seen: set[int] = set()
        articles: dict[str, tuple[datetime, str] | None] = {}
        headers = {"User-Agent": "Mozilla/5.0 (compatible; personal-job-alerts/1.0)"}
        async with httpx.AsyncClient(timeout=settings.JOBS_TIMEOUT_SECONDS, headers=headers, follow_redirects=True) as client:
            cities = CITIES[:max_pages] if max_pages is not None else CITIES
            for index, city in enumerate(cities):
                try:
                    response = await client.get(f"{base}/jobs-in-{city}")
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise JobSourceError(f"Failed to fetch FreshersVoice {city}: {exc}") from exc
                jobs = []
                for company, role, deadline, url in listing_rows(response.text, base):
                    if "asap" in deadline.lower():
                        continue
                    # A recent tentative date avoids fetching obviously stale rows.
                    tentative = parse_deadline(deadline, today)
                    if tentative is None or tentative < today or tentative > today + timedelta(days=60):
                        continue
                    key = "|".join((city, company.casefold(), role.casefold(), url.rstrip("/")))
                    source_id = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big") % (2**63 - 1)
                    if source_id in seen:
                        continue
                    seen.add(source_id)
                    if url not in articles:
                        try:
                            article = await client.get(url)
                            article.raise_for_status()
                            soup = BeautifulSoup(article.text, "html.parser")
                            published = soup.select_one('meta[property="article:published_time"]')
                            body = soup.select_one(".entry-content")
                            if not published or not body:
                                articles[url] = None
                            else:
                                timestamp = datetime.fromisoformat(published["content"].replace("Z", "+00:00"))
                                if timestamp.tzinfo is None:
                                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                                links = [
                                    f"{a.get_text(' ', strip=True)}: {urljoin(url, a['href'])}"
                                    for a in body.select("a[href]")
                                    if any(word in a.get_text(" ", strip=True).lower() for word in ("apply", "register", "registration"))
                                    and urlparse(urljoin(url, a["href"])).scheme in ("http", "https", "mailto")
                                ]
                                text = body.get_text(" ", strip=True)[:settings.JOBS_MAX_TEXT_CHARS]
                                if links:
                                    text += "\nApplication links: " + " | ".join(links)
                                articles[url] = (timestamp, text)
                        except (httpx.HTTPError, ValueError, KeyError) as exc:
                            logger.warning("Skipping FreshersVoice article %s: %s", url, exc)
                            articles[url] = None
                    article_data = articles[url]
                    if article_data is None:
                        continue
                    posted_at, body = article_data
                    actual_deadline = parse_deadline(deadline, posted_at.astimezone(IST).date())
                    if actual_deadline is None or not today <= actual_deadline <= today + timedelta(days=60):
                        continue
                    title = f"{company} - {role} - {city.title()}"
                    text = f"Company: {company}\nRole: {role}\nLocation: {city.title()}\nLast date: {actual_deadline}\n\n{body}"
                    jobs.append(RawJob(id=source_id, source=self.source, title=title, link=url, posted_at=posted_at.astimezone(timezone.utc), text=text))
                if jobs:
                    yield jobs
                if index < len(cities) - 1 and settings.JOBS_PAGE_DELAY_SECONDS > 0:
                    await asyncio.sleep(settings.JOBS_PAGE_DELAY_SECONDS)
