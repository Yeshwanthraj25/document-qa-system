import pytest

from src.models.dto.response_model import JobExtraction
from src.services import job_extraction_service
from src.utils.exceptions.custom_exceptions import ExtractionError


VALID_RESPONSE = (
    '{"company":"Example Systems","role_title":"Python Backend Developer",'
    '"job_type":"full_time","locations":["Bengaluru"],'
    '"min_experience_years":0,"max_experience_years":2,'
    '"eligible_batches":[2024,2025,2026],"apply_link":null,'
    '"summary":"Example Systems is hiring a Python Backend Developer in Bengaluru."}'
)


@pytest.mark.asyncio
async def test_extract_job_returns_validated_first_response(monkeypatch):
    calls = []

    async def fake_complete(system, user, max_tokens, temperature):
        calls.append((system, user, max_tokens, temperature))
        return VALID_RESPONSE

    monkeypatch.setattr(job_extraction_service, "complete", fake_complete)

    extraction = await job_extraction_service.extract_job("Backend Developer", "Post body")

    assert isinstance(extraction, JobExtraction)
    assert extraction.role_title == "Python Backend Developer"
    assert len(calls) == 1
    assert "Title: Backend Developer" in calls[0][1]
    assert "Post: Post body" in calls[0][1]
    assert calls[0][2:] == (600, 0)


@pytest.mark.asyncio
async def test_extract_job_retries_with_previous_bad_reply_and_error(monkeypatch):
    replies = iter(["not JSON", VALID_RESPONSE])
    users = []

    async def fake_complete(system, user, max_tokens, temperature):
        users.append(user)
        return next(replies)

    monkeypatch.setattr(job_extraction_service, "complete", fake_complete)

    extraction = await job_extraction_service.extract_job("Backend Developer", "Post body")

    assert extraction.company == "Example Systems"
    assert len(users) == 2
    assert "Previous reply:\nnot JSON" in users[1]
    assert "Your previous reply was invalid:" in users[1]


@pytest.mark.asyncio
async def test_extract_job_raises_after_two_invalid_replies(monkeypatch):
    async def fake_complete(system, user, max_tokens, temperature):
        return "not JSON"

    monkeypatch.setattr(job_extraction_service, "complete", fake_complete)

    with pytest.raises(ExtractionError):
        await job_extraction_service.extract_job("Backend Developer", "Post body")
