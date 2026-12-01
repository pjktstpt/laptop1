"""WhatsApp webhook verification."""
import hashlib
import hmac
from typing import Optional
import structlog

logger = structlog.get_logger(__name__)


class WebhookVerifier:
    def __init__(self, verify_token: str, app_secret: str):
        self.verify_token = verify_token
        self.app_secret = app_secret

    def verify_challenge(
        self, mode: Optional[str], token: Optional[str], challenge: Optional[str]
    ) -> Optional[str]:
        if mode == "subscribe" and token == self.verify_token:
            logger.info("Webhook verification successful")
            return challenge
        logger.warning("Webhook verification failed", mode=mode)
        return None

    def verify_signature(self, payload: bytes, signature: str) -> bool:
        if not self.app_secret:
            logger.warning("No app secret configured, skipping signature verification")
            return True
        if not signature.startswith("sha256="):
            return False
        expected = hmac.new(self.app_secret.encode(), payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(f"sha256={expected}", signature)
