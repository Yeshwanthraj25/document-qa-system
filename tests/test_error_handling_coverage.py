import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, Request

from src.utils import error_handler, error_logger
from src.utils.exceptions.custom_exceptions import InvalidDocumentError
from src.utils.exceptions.error_codes import ErrorCode


def request():
    req = Request({"type": "http", "method": "GET", "path": "/documents", "headers": [], "query_string": b""})
    req.state.request_id = "test-request"
    return req


@pytest.mark.asyncio
async def test_error_responses_and_decorator(monkeypatch):
    write = AsyncMock()
    monkeypatch.setattr(error_handler, "write_error_log", write)
    req = request()
    response = await error_handler.build_error_response(req, InvalidDocumentError(ErrorCode.EMPTY_FILE))
    assert response.status_code == 400
    assert json.loads(response.body)["errors"][0]["code"] == "EMPTY_FILE"
    response = await error_handler.build_error_response(req, RuntimeError("failure"))
    assert response.status_code == 500
    assert write.await_count == 2

    @error_handler.handle_errors
    async def endpoint(request):
        raise InvalidDocumentError(ErrorCode.EMPTY_FILE)

    assert (await endpoint(request=req)).status_code == 400
    with pytest.raises(InvalidDocumentError):
        await endpoint(req)

    @error_handler.handle_errors
    async def http_error(request):
        raise HTTPException(404)

    with pytest.raises(HTTPException):
        await http_error(request=req)


@pytest.mark.asyncio
async def test_error_log_is_best_effort(monkeypatch):
    @asynccontextmanager
    async def session():
        yield object()

    save = AsyncMock()
    monkeypatch.setattr(error_logger, "AsyncSessionLocal", session)
    monkeypatch.setattr(error_logger, "create_error_log", save)
    try:
        try:
            raise ValueError("root")
        except ValueError as exc:
            raise RuntimeError("outer") from exc
    except RuntimeError as exc:
        assert len(error_logger._exception_chain(exc)) == 2
        await error_logger.write_error_log(request(), exc, 500, "INTERNAL_ERROR")
    assert save.await_args.kwargs["request_id"] == "test-request"
    assert "ValueError" in save.await_args.kwargs["error_details"]
    save.side_effect = RuntimeError("database offline")
    await error_logger.write_error_log(None, ValueError(), 500, "INTERNAL_ERROR")
