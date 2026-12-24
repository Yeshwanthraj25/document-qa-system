from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.services import document_service as service
from src.utils.exceptions.custom_exceptions import DocumentNotFoundError, InvalidDocumentError, ServiceError


@pytest.fixture
def document():
    return SimpleNamespace(doc_id=uuid4(), filename="resume.txt", file_size=5, pages=1, uploaded_at=datetime.now(timezone.utc))


@pytest.mark.asyncio
async def test_upload_document(monkeypatch, document):
    monkeypatch.setattr(service, "load_document", lambda name, data: [(1, "hello")])
    monkeypatch.setattr(service, "split_text", lambda text: [(0, len(text), text)])
    embed = AsyncMock(return_value=[[0.1, 0.2]])
    save = AsyncMock(return_value=document)
    monkeypatch.setattr(service, "embed_texts", embed)
    monkeypatch.setattr(service, "create_document_with_chunks", save)
    result = await service.upload_document(object(), "resume.txt", b"hello")
    assert result.id == document.doc_id and result.chunks_count == 1
    embed.assert_awaited_once_with(["hello"])
    assert save.await_args.args[4][0]["chunk_number"] == 1


@pytest.mark.asyncio
async def test_upload_rejects_empty_and_wraps_unexpected_error(monkeypatch):
    with pytest.raises(InvalidDocumentError):
        await service.upload_document(object(), "a.txt", b"")
    def fail(*args):
        raise ValueError("bad parser")
    monkeypatch.setattr(service, "load_document", fail)
    with pytest.raises(ServiceError):
        await service.upload_document(object(), "a.txt", b"hello")


@pytest.mark.asyncio
async def test_document_operations(monkeypatch, document):
    session = object()
    monkeypatch.setattr(service, "list_documents", AsyncMock(return_value=([(document, 2)], 1)))
    monkeypatch.setattr(service, "get_document_with_chunk_count", AsyncMock(return_value=(document, 2)))
    monkeypatch.setattr(service, "delete_document", AsyncMock(return_value=True))
    listing = await service.list_documents_service(session, 0, 20)
    assert listing.pagination.total_count == 1 and listing.documents[0].chunks_count == 2
    assert (await service.get_document_service(session, document.doc_id)).id == document.doc_id
    assert await service.delete_document_service(session, document.doc_id) is None


@pytest.mark.asyncio
async def test_missing_documents_and_service_errors(monkeypatch):
    session, doc_id = object(), uuid4()
    monkeypatch.setattr(service, "get_document_with_chunk_count", AsyncMock(return_value=None))
    monkeypatch.setattr(service, "delete_document", AsyncMock(return_value=False))
    with pytest.raises(DocumentNotFoundError):
        await service.get_document_service(session, doc_id)
    with pytest.raises(DocumentNotFoundError):
        await service.delete_document_service(session, doc_id)
    for name, call in [
        ("list_documents", lambda: service.list_documents_service(session, 0, 20)),
        ("get_document_with_chunk_count", lambda: service.get_document_service(session, doc_id)),
        ("delete_document", lambda: service.delete_document_service(session, doc_id)),
    ]:
        monkeypatch.setattr(service, name, AsyncMock(side_effect=RuntimeError("failed")))
        with pytest.raises(ServiceError):
            await call()
