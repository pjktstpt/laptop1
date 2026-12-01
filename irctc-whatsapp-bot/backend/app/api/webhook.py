"""WhatsApp webhook endpoints."""
import asyncio
from fastapi import APIRouter, Request, HTTPException, Query
from fastapi.responses import PlainTextResponse
import structlog

from app.config import get_settings
from app.whatsapp.webhook_verification import WebhookVerifier
from app.whatsapp.message_handler import MessageHandler

router = APIRouter(tags=["webhook"])
logger = structlog.get_logger(__name__)
settings = get_settings()
verifier = WebhookVerifier(settings.whatsapp_verify_token, settings.whatsapp_app_secret or "")

_shared_handler: MessageHandler | None = None


def get_message_handler() -> MessageHandler:
    """Return a shared MessageHandler so in-memory sessions persist across requests."""
    global _shared_handler
    if _shared_handler is None:
        _shared_handler = MessageHandler()
    return _shared_handler


@router.get("/webhook")
async def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    """WhatsApp webhook verification challenge."""
    challenge = verifier.verify_challenge(hub_mode, hub_verify_token, hub_challenge)
    if challenge is None:
        raise HTTPException(status_code=403, detail="Verification failed")
    return PlainTextResponse(challenge)


@router.post("/webhook")
async def receive_webhook(request: Request):
    """Receive incoming WhatsApp messages."""
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")

    if settings.whatsapp_enabled and not verifier.verify_signature(body, signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        payload = await request.json()
        handler = get_message_handler()
        asyncio.create_task(handler.handle_webhook_payload(payload))
        return {"status": "received"}
    except Exception as e:
        logger.error("Webhook processing error", error=str(e))
        return {"status": "error", "detail": str(e)}


@router.post("/api/mock/message")
async def mock_message(request: Request):
    """Mock endpoint to simulate incoming WhatsApp messages in mock mode."""
    if not settings.mock_mode:
        raise HTTPException(status_code=403, detail="Mock mode is disabled")

    body = await request.json()
    phone = body.get("phone", "+919999999999")
    message = body.get("message", "")

    handler = get_message_handler()
    result = await handler.handle_mock_message(phone, message)
    return result


@router.post("/api/mock/reset")
async def mock_reset(request: Request):
    """Clear conversation context for a mock chat session."""
    if not settings.mock_mode:
        raise HTTPException(status_code=403, detail="Mock mode is disabled")

    body = await request.json()
    phone = body.get("phone", "+919999999999")
    handler = get_message_handler()
    await handler.conversation_manager.clear_session(phone)
    return {"status": "reset", "phone": phone}
