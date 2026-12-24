from datetime import datetime, timedelta

import httpx
import pytest

from src.client import findmyjobss_client as find, fresheroffcampus_client as campus, freshersvoice_client as voice
from src.settings import settings
from src.utils.exceptions.custom_exceptions import JobSourceError


def mock_http(monkeypatch, handler):
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))


def table(rows):
    return "<table>" + "".join(f'<tr><td><a href="{url}">{company}</a></td><td>{role}</td><td>{deadline}</td></tr>' for company, role, deadline, url in rows) + "</table>"


@pytest.mark.asyncio
async def test_voice_fetches_articles_and_filters_rows(monkeypatch):
    monkeypatch.setattr(settings, "TARGET_CITIES", ["chennai", "hyderabad"])
    base = settings.FRESHERSVOICE_BASE_URL.rstrip("/")
    deadline = (datetime.now(voice.IST) + timedelta(days=5)).strftime("%d %B %Y")
    published = datetime.now(voice.IST).isoformat()
    calls = []
    def handler(request):
        calls.append(request.url.path)
        if "jobs-in-" in request.url.path:
            return httpx.Response(200, text=table([("Example", "Developer", deadline, "/article"), ("Example", "Developer", deadline, "/article"), ("Other", "QA", "ASAP", "/other"), ("Old", "QA", "invalid", "/old")]))
        return httpx.Response(200, text=f'<meta property="article:published_time" content="{published}"><div class="entry-content">Python role <a href="https://example.com/apply">Apply now</a></div>')
    mock_http(monkeypatch, handler)
    pages = [page async for page in voice.FreshersVoiceClient().iter_pages(max_pages=1)]
    assert len(pages) == 1 and len(pages[0]) == 1
    assert pages[0][0].source == "freshersvoice"
    assert "https://example.com/apply" in pages[0][0].text
    assert len(calls) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("article", [httpx.Response(503), httpx.Response(200, text="no metadata"), httpx.Response(200, text='<meta property="article:published_time" content="invalid"><div class="entry-content">text</div>')])
async def test_voice_skips_unusable_articles(monkeypatch, article):
    monkeypatch.setattr(settings, "TARGET_CITIES", ["chennai"])
    deadline = (datetime.now(voice.IST) + timedelta(days=5)).strftime("%d %B %Y")
    def handler(request):
        return httpx.Response(200, text=table([("Example", "Developer", deadline, "/article")])) if "jobs-in-" in request.url.path else article
    mock_http(monkeypatch, handler)
    assert [page async for page in voice.FreshersVoiceClient().iter_pages()] == []


@pytest.mark.asyncio
async def test_voice_listing_failure_and_zero_limit(monkeypatch):
    monkeypatch.setattr(settings, "TARGET_CITIES", ["chennai"])
    mock_http(monkeypatch, lambda request: httpx.Response(503))
    assert [page async for page in voice.FreshersVoiceClient().iter_pages(0)] == []
    with pytest.raises(JobSourceError):
        _ = [page async for page in voice.FreshersVoiceClient().iter_pages()]


@pytest.mark.asyncio
async def test_findmyjobss_pagination_and_end(monkeypatch):
    calls = []
    def handler(request):
        calls.append(request.url.path)
        if len(calls) > 1:
            return httpx.Response(404)
        return httpx.Response(200, text='<article class="post"><h2 class="entry-title"><a href="/job">Developer</a></h2><span itemprop="datePublished">December 20, 2026</span></article><a class="next page-numbers">Next</a>')
    mock_http(monkeypatch, handler)
    pages = [page async for page in find.FindMyJobssClient().iter_pages(3)]
    assert len(pages) == 1 and len(calls) == 2
    assert pages[0][0].id > 0  # URL-derived fallback


@pytest.mark.asyncio
async def test_findmyjobss_failure(monkeypatch):
    mock_http(monkeypatch, lambda request: httpx.Response(500))
    with pytest.raises(JobSourceError):
        _ = [page async for page in find.FindMyJobssClient().iter_pages(1)]


@pytest.mark.asyncio
async def test_campus_skips_bad_posts_and_invalid_page(monkeypatch):
    monkeypatch.setattr(settings, "JOBS_PER_PAGE", 1)
    calls = []
    def handler(request):
        calls.append(request.url.params["page"])
        if len(calls) == 1:
            return httpx.Response(200, json=[{"bad": "post"}])
        return httpx.Response(400, json={"code": "rest_post_invalid_page_number"})
    mock_http(monkeypatch, handler)
    assert [page async for page in campus.FresherOffCampusClient().iter_pages(3)] == []
    assert calls == ["1", "2"]


@pytest.mark.asyncio
@pytest.mark.parametrize("response", [httpx.Response(500), httpx.Response(200, text="bad json"), httpx.Response(200, json={})])
async def test_campus_bad_responses(monkeypatch, response):
    mock_http(monkeypatch, lambda request: response)
    with pytest.raises(JobSourceError):
        _ = [page async for page in campus.FresherOffCampusClient().iter_pages(1)]
