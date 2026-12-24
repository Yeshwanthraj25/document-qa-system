import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.models.dto.input_dto import RawJob
from src.models.dto.response_model import JobExtraction, RuleDecision
from src.services import job_scrape_service as service
from src.utils.exceptions.custom_exceptions import ExtractionError, JobSourceError, ServiceError
from src.utils.exceptions.error_codes import ErrorCode


def job(id=1):
    return RawJob(id=id, source="test", title="Python Developer", link="https://example.com/job", posted_at=datetime.now(timezone.utc), text="Python Chennai")


@pytest.fixture
def repo():
    return SimpleNamespace(existing_ids=AsyncMock(return_value=set()), insert_new=AsyncMock(return_value={("test", 1)}), save_result=AsyncMock(), list_by_statuses=AsyncMock(return_value=[]))


@pytest.mark.asyncio
async def test_process_job_outcomes(monkeypatch, repo):
    monkeypatch.setattr(service, "stage1_title_filter", lambda title: SimpleNamespace(passed=False, reason="wrong_role"))
    assert await service._process_job(job(), repo, asyncio.Semaphore(1)) == "rejected_title"
    monkeypatch.setattr(service, "stage1_title_filter", lambda title: SimpleNamespace(passed=True))
    monkeypatch.setattr(service, "extract_job", AsyncMock(side_effect=ExtractionError(ErrorCode.EXTRACTION_FAILED)))
    assert await service._process_job(job(), repo, asyncio.Semaphore(1)) == "extraction_failed"
    monkeypatch.setattr(service, "extract_job", AsyncMock(return_value=JobExtraction()))
    monkeypatch.setattr(service, "evaluate_job", lambda *a, **kw: RuleDecision(passed=True, reasons=[], flags=[]))
    assert await service._process_job(job(), repo, asyncio.Semaphore(1)) == "matched"
    monkeypatch.setattr(service, "evaluate_job", lambda *a, **kw: RuleDecision(passed=False, reasons=["wrong_city"], flags=[]))
    assert await service._process_job(job(), repo, asyncio.Semaphore(1)) == "rejected_rules"


@pytest.mark.asyncio
@pytest.mark.parametrize("stop", [True, False])
async def test_source_existing_behavior(monkeypatch, repo, stop):
    class Source:
        stop_at_existing = stop
        async def iter_pages(self, max_pages=None):
            yield [job(1), job(2), job(2)]
            yield [job(3)]
    @asynccontextmanager
    async def factory():
        yield object()
    monkeypatch.setattr(service, "JobPostRepository", lambda session: repo)
    repo.existing_ids.return_value = {("test", 1)}
    repo.insert_new.return_value = set()
    result = await service._scrape_source(Source(), factory, asyncio.Semaphore(1), 2)
    assert result["stopped_at_existing"] is stop
    assert result["pages_fetched"] == (1 if stop else 2)
    assert result["duplicate_count"] >= 1


@pytest.mark.asyncio
async def test_scrape_wraps_source_failure(monkeypatch, repo):
    monkeypatch.setattr(service, "JobPostRepository", lambda session: repo)
    monkeypatch.setattr(type(service.settings), "get_job_sources", lambda self: [object()])
    monkeypatch.setattr(service, "_scrape_source", AsyncMock(side_effect=JobSourceError("offline")))
    with pytest.raises(ServiceError):
        await service.scrape_jobs(SimpleNamespace(bind=None))
