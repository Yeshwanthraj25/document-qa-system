from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.client.ai_model_invoke import REFUSAL
from src.models.dto.input_dto import ChatQueryRequest
from src.services import chat_service


@pytest.mark.asyncio
async def test_query_document_returns_and_persists_only_cited_passages(monkeypatch):
    document_id = uuid4()
    chunk_ids = [uuid4(), uuid4(), uuid4()]
    chunks = [
        SimpleNamespace(
            chunk_id=chunk_id,
            document_id=document_id,
            content=f"Passage content {index}",
            page_number=index,
            chunk_number=index,
        )
        for index, chunk_id in enumerate(chunk_ids, start=1)
    ]
    search_rows = [(chunk, "source.pdf", 0.1) for chunk in chunks]
    saved = {}

    async def embed_texts(_texts):
        return [[0.0] * 768]

    async def get_document(_session, _document_id):
        return object(), len(chunks)

    async def search_similar_chunks(_session, _document_id, _vector, _top_k):
        return search_rows

    async def generate_answer(_query, _passages):
        return "The answer uses passages one and three [1][3]."

    async def create_chat_message(
        _session, doc_id, query, answer, citations, processing_time_ms
    ):
        saved["doc_id"] = doc_id
        saved["query"] = query
        saved["answer"] = answer
        saved["citations"] = citations
        saved["processing_time_ms"] = processing_time_ms
        return SimpleNamespace(chat_id=uuid4())

    monkeypatch.setattr(chat_service, "embed_texts", embed_texts)
    monkeypatch.setattr(chat_service, "get_document_with_chunk_count", get_document)
    monkeypatch.setattr(chat_service, "search_similar_chunks", search_similar_chunks)
    monkeypatch.setattr(chat_service, "generate_answer", generate_answer)
    monkeypatch.setattr(chat_service, "create_chat_message", create_chat_message)

    result = await chat_service.query_document(
        object(), ChatQueryRequest(document_id=document_id, query="What is relevant?", top_k=3)
    )

    assert [citation.passage_number for citation in result.citations] == [1, 3]
    assert [citation["passage_number"] for citation in saved["citations"]] == [1, 3]
    assert all("chunk_text" not in citation for citation in saved["citations"])
    assert saved["doc_id"] == document_id
    assert saved["query"] == "What is relevant?"


@pytest.mark.asyncio
async def test_query_document_refusal_has_no_citations(monkeypatch):
    document_id = uuid4()
    chunk = SimpleNamespace(
        chunk_id=uuid4(),
        document_id=document_id,
        content="A passage unrelated to the question.",
        page_number=1,
        chunk_number=1,
    )
    saved = {}

    async def embed_texts(_texts):
        return [[0.0] * 768]

    async def get_document(_session, _document_id):
        return object(), 1

    async def search_similar_chunks(_session, _document_id, _vector, _top_k):
        return [(chunk, "source.pdf", 0.1)]

    async def generate_answer(_query, _passages):
        return REFUSAL

    async def create_chat_message(
        _session, _doc_id, _query, answer, citations, _processing_time_ms
    ):
        saved["answer"] = answer
        saved["citations"] = citations
        return SimpleNamespace(chat_id=uuid4())

    monkeypatch.setattr(chat_service, "embed_texts", embed_texts)
    monkeypatch.setattr(chat_service, "get_document_with_chunk_count", get_document)
    monkeypatch.setattr(chat_service, "search_similar_chunks", search_similar_chunks)
    monkeypatch.setattr(chat_service, "generate_answer", generate_answer)
    monkeypatch.setattr(chat_service, "create_chat_message", create_chat_message)

    result = await chat_service.query_document(
        object(), ChatQueryRequest(document_id=document_id, query="Unknown fact")
    )

    assert result.answer == REFUSAL
    assert result.citations == []
    assert saved["citations"] == []


@pytest.mark.asyncio
async def test_get_chat_history_maps_nullable_document_and_pagination(monkeypatch):
    chat_id = uuid4()
    message = SimpleNamespace(
        chat_id=chat_id,
        doc_id=None,
        query="A global question",
        answer="A cited answer [1].",
        citations=[
            {
                "chunk_id": str(uuid4()),
                "document_id": str(uuid4()),
                "document_name": "source.pdf",
                "page_number": 1,
                "relevance_score": 0.91,
                "passage_number": 1,
            }
        ],
        processing_time_ms=123,
        created_at=datetime.now(timezone.utc),
    )

    async def list_messages(_session, document_id, skip, limit):
        assert document_id is None
        assert (skip, limit) == (5, 10)
        return [message], 21

    monkeypatch.setattr(chat_service, "list_chat_messages", list_messages)

    result = await chat_service.get_chat_history(object(), None, skip=5, limit=10)

    assert len(result.messages) == 1
    assert result.messages[0].id == chat_id
    assert result.messages[0].document_id is None
    assert result.messages[0].citations[0].passage_number == 1
    assert result.pagination.total_count == 21
    assert result.pagination.skip == 5
    assert result.pagination.limit == 10
