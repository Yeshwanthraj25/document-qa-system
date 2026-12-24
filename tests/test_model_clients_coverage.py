from unittest.mock import AsyncMock

import httpx
import pytest

from src.client import ai_model_invoke as llm, embedding_client as embeddings
from src.utils.exceptions.custom_exceptions import ClientError


@pytest.fixture
def configured(monkeypatch):
    settings = llm.settings
    for key, value in {"CLOUDFLARE_ACCOUNT_ID": "test", "CLOUDFLARE_API_TOKEN": "test", "MAX_RETRIES": 2, "RETRYABLE_STATUS": [429, 503], "EMBEDDING_DIMENSION": 2, "EMBEDDING_BATCH_SIZE": 2}.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setattr(llm.asyncio, "sleep", AsyncMock())
    return settings


def use_transport(monkeypatch, handler):
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))


@pytest.mark.asyncio
async def test_completion_and_rag_payload(monkeypatch, configured):
    import json
    payloads = []
    def handler(request):
        payloads.append(json.loads(request.content))
        return httpx.Response(200, json={"success": True, "result": {"response": " answer ", "usage": {}}})
    use_transport(monkeypatch, handler)
    assert await llm.complete("system", "user", max_tokens=123, temperature=0) == "answer"
    assert await llm.generate_answer("question", ["first", "second"]) == "answer"
    assert payloads[0]["messages"][0]["content"] == "system"
    assert payloads[0]["max_tokens"] == 123 and payloads[0]["temperature"] == 0
    assert "[2] second" in payloads[1]["messages"][1]["content"]


@pytest.mark.asyncio
async def test_completion_retries_then_succeeds(monkeypatch, configured):
    responses = iter([httpx.Response(429), httpx.Response(200, json={"success": True, "result": {"choices": [{"message": {"content": "ok"}}]}})])
    use_transport(monkeypatch, lambda request: next(responses))
    assert await llm.complete("s", "u") == "ok"
    llm.asyncio.sleep.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("response", [httpx.Response(400), httpx.Response(503), httpx.Response(200, text="bad"), httpx.Response(200, json={"success": False, "result": {"response": "no"}}), httpx.Response(200, json={"success": True, "result": {"response": 3}})])
async def test_completion_errors(monkeypatch, configured, response):
    use_transport(monkeypatch, lambda request: response)
    with pytest.raises(ClientError):
        await llm.complete("s", "u")


@pytest.mark.asyncio
async def test_completion_transport_failure_and_missing_config(monkeypatch, configured):
    def fail(request):
        raise httpx.ConnectError("offline", request=request)
    use_transport(monkeypatch, fail)
    with pytest.raises(ClientError):
        await llm.complete("s", "u")
    monkeypatch.setattr(configured, "CLOUDFLARE_API_TOKEN", "")
    with pytest.raises(ClientError):
        await llm.complete("s", "u")


@pytest.mark.asyncio
async def test_embedding_batches(monkeypatch, configured):
    import json
    batches = []
    def handler(request):
        batch = json.loads(request.content)["text"]
        batches.append(batch)
        return httpx.Response(200, json={"success": True, "result": {"data": [[1, 2] for _ in batch]}})
    use_transport(monkeypatch, handler)
    assert await embeddings.embed_texts([]) == []
    assert await embeddings.embed_texts(["a", "b", "c"]) == [[1, 2]] * 3
    assert batches == [["a", "b"], ["c"]]


@pytest.mark.asyncio
@pytest.mark.parametrize("response", [httpx.Response(400), httpx.Response(503), httpx.Response(200, text="bad"), httpx.Response(200, json={"success": True, "result": {"data": [[1]]}})])
async def test_embedding_errors(monkeypatch, configured, response):
    use_transport(monkeypatch, lambda request: response)
    with pytest.raises(ClientError):
        await embeddings.embed_texts(["a"])


@pytest.mark.asyncio
async def test_embedding_transport_and_config_errors(monkeypatch, configured):
    def fail(request):
        raise httpx.ConnectError("offline", request=request)
    use_transport(monkeypatch, fail)
    with pytest.raises(ClientError):
        await embeddings.embed_texts(["a"])
    monkeypatch.setattr(configured, "CLOUDFLARE_API_TOKEN", "")
    with pytest.raises(ClientError):
        await embeddings.embed_texts(["a"])
