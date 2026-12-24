from datetime import datetime, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.models.dto.response_model import DocumentMetadata, DocumentListData, Pagination, ChatHistoryData, ChatQueryData
from src.routes import chat_route, document
from src.repository.database import get_db


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(document.router)
    app.include_router(chat_route.router)
    app.dependency_overrides[get_db] = lambda: object()
    with TestClient(app) as test_client:
        yield test_client


def test_document_routes(client, monkeypatch):
    doc = DocumentMetadata(id=uuid4(), filename="resume.txt", file_size=5, pages=1, chunks_count=1, uploaded_at=datetime.now(timezone.utc))
    monkeypatch.setattr(document, "upload_document", AsyncMock(return_value=doc))
    monkeypatch.setattr(document, "list_documents_service", AsyncMock(return_value=DocumentListData(documents=[doc], pagination=Pagination(total_count=1, skip=0, limit=10))))
    monkeypatch.setattr(document, "get_document_service", AsyncMock(return_value=doc))
    monkeypatch.setattr(document, "delete_document_service", AsyncMock())
    base = "/api/v1/documents"
    assert client.post(base + "/upload", files={"file": ("resume.txt", b"hello", "text/plain")}).status_code == 201
    assert client.get(base + "/list").json()["data"]["pagination"]["total_count"] == 1
    assert client.get(base + f"/{doc.id}").json()["data"]["filename"] == "resume.txt"
    assert client.delete(base + f"/{doc.id}").status_code == 200


def test_chat_routes(client, monkeypatch):
    monkeypatch.setattr(chat_route, "query_document", AsyncMock(return_value=ChatQueryData(query="hello", answer="answer", citations=[], processing_time_ms=1)))
    history = ChatHistoryData(messages=[], pagination=Pagination(total_count=0, skip=0, limit=20))
    monkeypatch.setattr(chat_route, "get_chat_history", AsyncMock(return_value=history))
    base = "/api/v1/chat"
    assert client.post(base + "/query", json={"query": "hello"}).json()["data"]["answer"] == "answer"
    assert client.get(base + "/history").status_code == 200
    assert client.get(base + f"/history/{uuid4()}").status_code == 200
