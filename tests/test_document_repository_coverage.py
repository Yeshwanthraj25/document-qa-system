from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from src.repository import chat_repository as chat, document_repository as repo
from src.utils.exceptions.custom_exceptions import RepositoryError


@pytest.fixture
def session():
    return MagicMock(execute=AsyncMock(return_value=MagicMock()), scalar=AsyncMock(return_value=None), commit=AsyncMock(), rollback=AsyncMock(), flush=AsyncMock(), refresh=AsyncMock())


@pytest.mark.asyncio
async def test_document_repository_operations(session):
    doc_id, doc = uuid4(), object()
    saved = await repo.create_document_with_chunks(session, "a.txt", 5, 1, [{"chunk_number": 1, "page_number": 1, "start_char": 0, "end_char": 5, "content": "hello"}], [[0.1]], "model")
    assert saved.filename == "a.txt"
    session.execute.return_value.all.return_value = [(doc, 2)]
    session.scalar.return_value = 1
    assert await repo.list_documents(session, 0, 10) == ([(doc, 2)], 1)
    session.execute.return_value.first.return_value = (doc, 2)
    assert await repo.get_document_with_chunk_count(session, doc_id) == (doc, 2)
    session.execute.return_value.first.return_value = None
    assert await repo.get_document_with_chunk_count(session, None) is None
    session.execute.return_value.rowcount = 1
    assert await repo.delete_document(session, doc_id) is True
    session.execute.return_value.rowcount = 0
    assert await repo.delete_document(session, doc_id) is False
    assert await repo.search_similar_chunks(session, doc_id, [0.1], 2) == [(doc, 2)]
    assert await repo.search_similar_chunks(session, None, [0.1], 2) == [(doc, 2)]


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["create", "list", "get", "delete", "search", "chat_create", "chat_list"])
async def test_repository_errors(session, operation):
    session.execute.side_effect = SQLAlchemyError("unavailable")
    session.flush.side_effect = SQLAlchemyError("unavailable")
    session.commit.side_effect = SQLAlchemyError("unavailable")
    operations = {
        "create": lambda: repo.create_document_with_chunks(session, "a.txt", 1, 1, [], [], "model"),
        "list": lambda: repo.list_documents(session, 0, 10),
        "get": lambda: repo.get_document_with_chunk_count(session, uuid4()),
        "delete": lambda: repo.delete_document(session, uuid4()),
        "search": lambda: repo.search_similar_chunks(session, None, [0.1], 2),
        "chat_create": lambda: chat.create_chat_message(session, None, "q", "a", [], 1),
        "chat_list": lambda: chat.list_chat_messages(session, None, 0, 10),
    }
    with pytest.raises(RepositoryError):
        await operations[operation]()


@pytest.mark.asyncio
async def test_chat_repository(session):
    doc_id = uuid4()
    message = await chat.create_chat_message(session, doc_id, "question", "answer", [], 12)
    assert message.query == "question" and message.doc_id == doc_id
    session.execute.return_value.scalars.return_value.all.return_value = [message]
    session.scalar.return_value = 1
    assert await chat.list_chat_messages(session, doc_id, 0, 10) == ([message], 1)
    session.scalar.return_value = None
    assert await chat.list_chat_messages(session, None, 0, 10) == ([message], 0)
