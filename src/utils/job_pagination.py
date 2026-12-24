import asyncio
from collections.abc import AsyncIterator

from src.settings import settings


async def iter_page_numbers(max_pages: int | None = None, available: int | None = None) -> AsyncIterator[int]:
    limit = settings.JOBS_MAX_PAGES
    if max_pages is not None:
        limit = min(limit, max_pages)
    if available is not None:
        limit = min(limit, available)
    for page_number in range(1, limit + 1):
        if page_number > 1 and settings.JOBS_PAGE_DELAY_SECONDS > 0:
            await asyncio.sleep(settings.JOBS_PAGE_DELAY_SECONDS)
        yield page_number
