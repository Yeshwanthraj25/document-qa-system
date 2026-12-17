import httpx

from src.settings import settings
from src.utils.exceptions.custom_exceptions import NotificationError
from src.utils.exceptions.error_codes import ErrorCode


class TelegramBotClient:
    """Send direct messages through the Telegram Bot API."""

    def __init__(self) -> None:
        self.base_url = settings.TELEGRAM_API_BASE_URL.rstrip("/")
        self.bot_token = settings.TELEGRAM_BOT_TOKEN
        self.chat_id = settings.TELEGRAM_CHAT_ID

    async def send_message(self, text: str) -> str:
        if not self.bot_token or not self.chat_id:
            raise NotificationError(
                ErrorCode.TELEGRAM_SEND_FAILED,
                "Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to enable Telegram alerts",
            )

        url = f"{self.base_url}/bot{self.bot_token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(
                    url,
                    json={"chat_id": self.chat_id, "text": text, "disable_web_page_preview": True},
                )
                response.raise_for_status()
                result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise NotificationError(
                ErrorCode.TELEGRAM_SEND_FAILED,
                f"Telegram API request failed: {exc}",
            ) from exc

        if not result.get("ok"):
            raise NotificationError(
                ErrorCode.TELEGRAM_SEND_FAILED,
                result.get("description", "Telegram rejected the message"),
            )

        message_id = result.get("result", {}).get("message_id")
        return str(message_id) if message_id is not None else "sent"
