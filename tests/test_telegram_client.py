import pytest

from src.client import telegram_client
from src.client.telegram_client import TelegramBotClient
from src.settings import settings
from src.utils.exceptions.custom_exceptions import NotificationError


@pytest.mark.asyncio
async def test_telegram_client_sends_message(monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "123:token")
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", "98765")
    requests = []

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"ok": True, "result": {"message_id": 42}}

    class FakeAsyncClient:
        def __init__(self, timeout):
            assert timeout == 20.0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, json):
            requests.append((url, json))
            return FakeResponse()

    monkeypatch.setattr(telegram_client.httpx, "AsyncClient", FakeAsyncClient)

    message_id = await TelegramBotClient().send_message("Python job in Chennai")

    assert message_id == "42"
    url, payload = requests[0]
    assert url.endswith("/bot123:token/sendMessage")
    assert payload["chat_id"] == "98765"
    assert payload["text"] == "Python job in Chennai"
    assert payload["disable_web_page_preview"] is True


@pytest.mark.asyncio
async def test_telegram_client_requires_credentials(monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", "")

    with pytest.raises(NotificationError):
        await TelegramBotClient().send_message("job alert")
