from datetime import datetime, timezone

import pytest

from src.models.dto.input_dto import RawJob
from src.models.dto.response_model import JobExtraction
from src.repository.schema.schema import JobPostStatus
from src.services import job_scrape_service


def make_job(source_id: int, title: str) -> RawJob:
    return RawJob(
        id=source_id,
        title=title,
        link=f"https://example.test/jobs/{source_id}",
        posted_at=datetime.now(timezone.utc),
        text=f"Post body for {source_id}",
    )


@pytest.mark.asyncio
async def test_scrape_processes_only_stage1_passes_and_stops_at_existing_id(monkeypatch):
    first = make_job(101, "Python Backend Developer Chennai | 0-1 Years")
    wrong_city = make_job(102, "QA Engineer Pune | 0-1 Years")
    already_seen = make_job(99, "Python Engineer Chennai")
    later_page = make_job(88, "Python Engineer Hyderabad")
    inserted_batches = []
    saved_results = []
    llm_titles = []
    fetched_pages = []

    class FakeRepository:
        def __init__(self, _session):
            pass

        async def list_by_statuses(self, statuses, limit):
            assert statuses == [JobPostStatus.NEW, JobPostStatus.EXTRACTION_FAILED]
            assert limit == 100
            return []

        async def existing_ids(self, jobs):
            return {(job.source, job.id) for job in jobs if job.id == 99}

        async def insert_new(self, jobs):
            inserted_batches.append([job.id for job in jobs])
            return {(job.source, job.id) for job in jobs}

        async def save_result(self, source_id, status, extraction=None, decision=None, source=None):
            saved_results.append((source_id, status, extraction, decision))

    class FakeClient:
        async def iter_pages(self, after=None, max_pages=None):
            assert after is None
            assert max_pages == 2
            fetched_pages.append(1)
            yield [first, wrong_city, already_seen]
            fetched_pages.append(2)
            yield [later_page]

    async def fake_extract(title, text):
        llm_titles.append(title)
        return JobExtraction(
            company="Example",
            role_title="Python Backend Developer",
            locations=["Chennai"],
            min_experience_years=0,
        )

    monkeypatch.setattr(job_scrape_service, "JobPostRepository", FakeRepository)
    monkeypatch.setattr(job_scrape_service, "JobSourceClient", FakeClient)
    class EmptySource:
        async def iter_pages(self, **kwargs):
            if False:
                yield []

    monkeypatch.setattr(job_scrape_service, "FresherOffCampusClient", EmptySource)
    monkeypatch.setattr(job_scrape_service, "FreshersVoiceClient", EmptySource)
    monkeypatch.setattr(job_scrape_service, "FindMyJobssClient", EmptySource)
    monkeypatch.setattr(job_scrape_service, "extract_job", fake_extract)

    result = await job_scrape_service.scrape_jobs(object(), max_pages=2)

    assert inserted_batches == [[101, 102]]
    assert llm_titles == [first.title]
    assert fetched_pages == [1]
    assert [(source_id, status) for source_id, status, _, _ in saved_results] == [
        (101, JobPostStatus.MATCHED),
        (102, JobPostStatus.REJECTED_TITLE),
    ]
    assert result.pages_fetched == 1
    assert result.posts_seen == 3
    assert result.inserted == 2
    assert result.duplicates == 1
    assert result.matched == 1
    assert result.rejected_title == 1
    assert result.stopped_at_existing is True
