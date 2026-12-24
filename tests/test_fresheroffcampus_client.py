import hashlib

import httpx
import pytest

from src.client import fresheroffcampus_client
from src.settings import settings


@pytest.mark.asyncio
async def test_wordpress_posts_keep_existing_ids_and_stop_at_last_page(monkeypatch):
    monkeypatch.setattr(settings, "JOBS_PAGE_DELAY_SECONDS", 0)
    monkeypatch.setattr(settings, "JOBS_PER_PAGE", 1)
    requests = []
    original_client = httpx.AsyncClient
    link = "https://www.fresheroffcampus.com/example"

    def handler(request):
        requests.append(request.url.params["page"])
        return httpx.Response(200, headers={"X-WP-TotalPages": "1"}, json=[{
            "id": 123, "link": link + "/", "date_gmt": "2026-12-20T12:00:00",
            "title": {"rendered": "Python &amp; Backend"},
            "content": {"rendered": '<p>Chennai</p><a href="https://example.com/jobs/123">Apply</a>'},
        }])

    monkeypatch.setattr(fresheroffcampus_client.httpx, "AsyncClient",
                        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs))
    pages = [page async for page in fresheroffcampus_client.FresherOffCampusClient().iter_pages(max_pages=3)]
    job = pages[0][0]
    assert requests == ["1"]
    assert job.id == int.from_bytes(hashlib.sha256(link.encode()).digest()[:8], "big") % (2**63 - 1)
    assert job.source == "fresheroffcampus"
    assert job.title == "Python & Backend"
    assert "https://example.com/jobs/123" in job.text
    assert job.posted_at.utcoffset().total_seconds() == 0
