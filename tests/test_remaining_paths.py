import httpx
import pytest
from unittest.mock import AsyncMock, MagicMock

from src.client import jobviareferral_client as via
from src.repository.error_log_repository import create_error_log
from src.utils.exceptions.custom_exceptions import JobSourceError, RepositoryError
from sqlalchemy.exc import SQLAlchemyError


@pytest.mark.asyncio
@pytest.mark.parametrize("response", [
    httpx.Response(400, json={"code": "rest_post_invalid_page_number"}),
    httpx.Response(400, text="bad request"),
    httpx.Response(200, json={"unexpected": True}),
    httpx.Response(200, text="bad json"),
])
async def test_via_response_errors(monkeypatch, response):
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(lambda req: response), **kw))
    pages = via.JobViaReferralClient().iter_pages(1)
    if response.status_code == 400 and response.text.startswith('{'):
        assert [page async for page in pages] == []
    else:
        with pytest.raises(JobSourceError):
            _ = [page async for page in pages]


@pytest.mark.asyncio
async def test_via_malformed_posts_and_links(monkeypatch):
    original = httpx.AsyncClient
    post = {"id": 1, "date_gmt": "2026-12-20T12:00:00", "link": "https://example.com/job", "title": {"rendered": " A &amp; B "}, "content": {"rendered": '<p>Job <a href="mailto:jobs@example.com">Email</a> <a href="#top">Top</a></p>'}}
    def handler(request):
        return httpx.Response(200, headers={"X-WP-TotalPages": "invalid"}, json=[{"bad": True}, post])
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
    client = via.JobViaReferralClient()
    assert [page async for page in client.iter_pages(0)] == []
    pages = [page async for page in client.iter_pages(1)]
    assert len(pages[0]) == 1 and pages[0][0].title == "A & B"
    assert "mailto:jobs@example.com" in pages[0][0].text


@pytest.mark.asyncio
async def test_error_log_repository(monkeypatch):
    session = MagicMock(commit=AsyncMock(), refresh=AsyncMock(), rollback=AsyncMock())
    kwargs = dict(file_name="test.py", function_name="test", status_code=500, error_code="INTERNAL_ERROR", request_id="test", log_data="GET /", error_details="failure")
    await create_error_log(session, **kwargs)
    session.commit.side_effect = SQLAlchemyError("offline")
    with pytest.raises(RepositoryError):
        await create_error_log(session, **kwargs)
    session.rollback.assert_awaited_once()
