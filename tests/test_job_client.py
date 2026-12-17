from datetime import datetime, timezone

import httpx
import pytest

from src.client import job_client
from src.client.job_client import JobSourceClient
from src.settings import settings
from src.utils.exceptions.custom_exceptions import JobSourceError

_REAL_ASYNC_CLIENT = httpx.AsyncClient


def use_mock_transport(monkeypatch, transport: httpx.AsyncBaseTransport) -> None:
    def make_client(*args, **kwargs):
        return _REAL_ASYNC_CLIENT(*args, transport=transport, **kwargs)

    monkeypatch.setattr(job_client.httpx, "AsyncClient", make_client)


def make_post(post_id: int) -> dict:
    return {
        "id": post_id,
        "date_gmt": "2026-12-14T08:00:00",
        "link": f"https://example.test/jobs/{post_id}",
        "title": {"rendered": f"Python Engineer {post_id}"},
        "content": {"rendered": f"<p>Job description {post_id}</p>"},
    }


@pytest.mark.asyncio
async def test_iter_pages_yields_full_and_short_pages_then_stops(monkeypatch):
    monkeypatch.setattr(settings, "JOBS_PAGE_DELAY_SECONDS", 0)
    requested_pages = []
    page_sizes = {1: 20, 2: 20, 3: 4}

    async def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        requested_pages.append(page)
        return httpx.Response(
            200,
            headers={"X-WP-TotalPages": "8"},
            json=[make_post(page * 100 + index) for index in range(page_sizes[page])],
        )

    use_mock_transport(monkeypatch, httpx.MockTransport(handler))
    client = JobSourceClient()
    pages = [page async for page in client.iter_pages(max_pages=5)]

    assert [len(page) for page in pages] == [20, 20, 4]
    assert requested_pages == [1, 2, 3]
    assert pages[0][0].title == "Python Engineer 100"


@pytest.mark.asyncio
async def test_iter_pages_uses_total_pages_header_to_avoid_past_end_request(monkeypatch):
    monkeypatch.setattr(settings, "JOBS_PAGE_DELAY_SECONDS", 0)
    requested_pages = []

    async def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        requested_pages.append(page)
        return httpx.Response(
            200,
            headers={"X-WP-TotalPages": "1"},
            json=[make_post(index) for index in range(20)],
        )

    use_mock_transport(monkeypatch, httpx.MockTransport(handler))
    client = JobSourceClient()
    pages = [page async for page in client.iter_pages(max_pages=10)]

    assert len(pages) == 1
    assert len(pages[0]) == 20
    assert requested_pages == [1]


@pytest.mark.asyncio
async def test_iter_pages_sends_after_cutoff_to_wordpress(monkeypatch):
    monkeypatch.setattr(settings, "JOBS_PAGE_DELAY_SECONDS", 0)
    cutoff = datetime(2026, 12, 12, 8, 30, tzinfo=timezone.utc)
    requested_after = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requested_after.append(request.url.params["after"])
        return httpx.Response(200, headers={"X-WP-TotalPages": "0"}, json=[])

    use_mock_transport(monkeypatch, httpx.MockTransport(handler))
    client = JobSourceClient()
    pages = [page async for page in client.iter_pages(after=cutoff, max_pages=2)]

    assert pages == []
    assert requested_after == ["2026-12-12T08:30:00+00:00"]


@pytest.mark.asyncio
async def test_iter_pages_wraps_real_http_failures(monkeypatch):
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="temporary failure")

    use_mock_transport(monkeypatch, httpx.MockTransport(handler))
    client = JobSourceClient()

    with pytest.raises(JobSourceError, match="page 1"):
        _ = [page async for page in client.iter_pages(max_pages=1)]


@pytest.mark.asyncio
async def test_midstream_failure_preserves_already_yielded_pages(monkeypatch):
    monkeypatch.setattr(settings, "JOBS_PAGE_DELAY_SECONDS", 0)

    async def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        if page == 1:
            return httpx.Response(
                200,
                headers={"X-WP-TotalPages": "2"},
                json=[make_post(index) for index in range(20)],
            )
        return httpx.Response(503, text="temporary failure")

    use_mock_transport(monkeypatch, httpx.MockTransport(handler))
    client = JobSourceClient()
    pages = client.iter_pages(max_pages=2)

    first_page = await anext(pages)
    assert len(first_page) == 20
    with pytest.raises(JobSourceError, match="page 2"):
        await anext(pages)
