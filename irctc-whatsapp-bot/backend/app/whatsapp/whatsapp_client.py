"""WhatsApp Business Cloud API client."""
from typing import Optional
import httpx
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import get_settings

logger = structlog.get_logger(__name__)
settings = get_settings()

WA_API_BASE = f"https://graph.facebook.com/{settings.whatsapp_api_version}"


class WhatsAppClient:
    def __init__(self):
        self.phone_number_id = settings.whatsapp_phone_number_id
        self.access_token = settings.whatsapp_access_token
        self.mock_mode = settings.mock_mode or not settings.whatsapp_enabled
        self._sent_messages: list = []

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def send_text_message(self, to: str, text: str) -> Optional[str]:
        if self.mock_mode:
            msg_id = f"mock_{len(self._sent_messages) + 1}"
            self._sent_messages.append({"to": to, "text": text, "id": msg_id})
            logger.info("MOCK WhatsApp message", to=to, text=text[:100])
            return msg_id

        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": text[:4096]},
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{WA_API_BASE}/{self.phone_number_id}/messages",
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("messages", [{}])[0].get("id")

    def get_mock_messages(self) -> list:
        return self._sent_messages.copy()
