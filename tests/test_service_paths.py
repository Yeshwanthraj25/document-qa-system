from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.models.dto.input_dto import ChatQueryRequest
from src.services import chat_service as chat, job_extraction_service as jobs
from src.utils import chunking
from src.utils.exceptions.custom_exceptions import DocumentNotFoundError, JobPostNotFoundError, ServiceError


def test_recursive_and_configured_chunking(monkeypatch):
    with pytest.raises(ValueError):
        chunking.chunking_recursive("text", 5, 5)
    assert chunking.chunking_recursive("", 5, 1) == []
    text = "First sentence. Second sentence. Third sentence."
    chunks = chunking.chunking_recursive(text, 20, 3)
    assert chunks and all(text[start:end] == content for start, end, content in chunks)
    monkeypatch.setattr(chunking.settings, "CHUNKING_STRATEGY", "recursive")
    assert chunking.split_text("hello") == [(0, 5, "hello")]
    monkeypatch.setattr(chunking.settings, "CHUNKING_STRATEGY", "fixed")
    assert chunking.split_text("hello") == [(0, 5, "hello")]


@pytest.mark.asyncio
async def test_chat_citations_and_refusal(monkeypatch):
    doc_id = uuid4()
    chunk = SimpleNamespace(chunk_id=uuid4(), document_id=doc_id, chunk_number=1, page_number=1, content="Python")
    monkeypatch.setattr(chat, "embed_texts", AsyncMock(return_value=[[0.1]]))
    monkeypatch.setattr(chat, "search_similar_chunks", AsyncMock(return_value=[(chunk, "resume", 0.0)]))
    monkeypatch.setattr(chat, "generate_answer", AsyncMock(return_value="Python [1]"))
    monkeypatch.setattr(chat, "create_chat_message", AsyncMock(return_value=SimpleNamespace(chat_id=uuid4())))
    result = await chat.query_document(object(), ChatQueryRequest(query="Skills?"))
    assert len(result.citations) == 1 and result.citations[0].passage_number == 1
    monkeypatch.setattr(chat, "generate_answer", AsyncMock(return_value=chat.REFUSAL))
    result = await chat.query_document(object(), ChatQueryRequest(query="Skills?"))
    assert result.citations == [] and result.answer == chat.REFUSAL
    monkeypatch.setattr(chat, "search_similar_chunks", AsyncMock(return_value=[]))
    monkeypatch.setattr(chat, "create_chat_message", AsyncMock(side_effect=RuntimeError()))
    assert (await chat.query_document(object(), ChatQueryRequest(query="Skills?"))).message_id is None


@pytest.mark.asyncio
async def test_chat_history_and_errors(monkeypatch):
    doc_id = uuid4()
    monkeypatch.setattr(chat, "get_document_with_chunk_count", AsyncMock(return_value=None))
    with pytest.raises(DocumentNotFoundError):
        await chat.get_chat_history(object(), doc_id, 0, 10)
    with pytest.raises(DocumentNotFoundError):
        await chat.query_document(object(), ChatQueryRequest(document_id=doc_id, query="hello"))
    monkeypatch.setattr(chat, "list_chat_messages", AsyncMock(return_value=([], 0)))
    assert (await chat.get_chat_history(object(), None, 0, 10)).pagination.total_count == 0
    monkeypatch.setattr(chat, "list_chat_messages", AsyncMock(side_effect=ValueError()))
    with pytest.raises(ServiceError):
        await chat.get_chat_history(object(), None, 0, 10)
    monkeypatch.setattr(chat, "embed_texts", AsyncMock(side_effect=ValueError()))
    with pytest.raises(ServiceError):
        await chat.query_document(object(), ChatQueryRequest(query="hello"))


@pytest.mark.asyncio
async def test_job_listing_and_missing(monkeypatch):
    from src.models.dto.response_model import JobPostData
    now = datetime.now(timezone.utc)
    job = SimpleNamespace(source="test", source_id=1, title="Developer", link="https://example.com", posted_at=now, text="Python", scraped_at=now, extraction=None, decision=None, status="new", notified_at=None)
    repo = SimpleNamespace(list_jobs=AsyncMock(return_value=([job], 1)), get_by_id=AsyncMock(return_value=job))
    monkeypatch.setattr(jobs, "JobPostRepository", lambda session: repo)
    assert (await jobs.list_job_posts(object(), None, 20, 0)).pagination.total_count == 1
    assert isinstance(await jobs.get_job_post(object(), 1, "test"), JobPostData)
    repo.get_by_id.return_value = None
    with pytest.raises(JobPostNotFoundError):
        await jobs.get_job_post(object(), 2)
    repo.list_jobs.side_effect = ValueError()
    with pytest.raises(ServiceError):
        await jobs.list_job_posts(object(), None, 20, 0)
    repo.get_by_id.side_effect = ValueError()
    with pytest.raises(ServiceError):
        await jobs.get_job_post(object(), 2)
