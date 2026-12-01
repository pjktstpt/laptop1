"""Tests for WhatsApp webhook verification, client, and message handler."""
from __future__ import annotations

import hashlib
import hmac
import json

import pytest

from app.whatsapp.message_handler import MessageHandler
from app.whatsapp.webhook_verification import WebhookVerifier
from app.whatsapp.whatsapp_client import WhatsAppClient


def test_webhook_verify_challenge():
    verifier = WebhookVerifier(verify_token="my-secret-token", app_secret="app-secret-123")
    assert verifier.verify_challenge("subscribe", "my-secret-token", "123456") == "123456"
    assert verifier.verify_challenge("subscribe", "wrong-token", "123456") is None
    assert verifier.verify_challenge("unsubscribe", "my-secret-token", "123456") is None


def test_webhook_verify_signature():
    secret = "super-secret-app-key"
    verifier = WebhookVerifier(verify_token="tok", app_secret=secret)
    payload = json.dumps({"object": "whatsapp_business_account"}).encode("utf-8")
    digest = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()

    assert verifier.verify_signature(payload, f"sha256={digest}") is True
    assert verifier.verify_signature(b'{"tampered": true}', f"sha256={digest}") is False
    assert verifier.verify_signature(payload, "invalid-prefix") is False


@pytest.mark.asyncio
async def test_whatsapp_client_mock_mode():
    client = WhatsAppClient()
    client.mock_mode = True
    msg_id = await client.send_text_message("+919876543210", "Hello from test")
    assert msg_id == "mock_1"
    sent = client.get_mock_messages()
    assert len(sent) == 1
    assert sent[0]["to"] == "+919876543210"
    assert sent[0]["text"] == "Hello from test"


@pytest.mark.asyncio
async def test_message_handler_mock_message_and_session_isolation():
    handler = MessageHandler()
    handler.client.mock_mode = True

    res = await handler.handle_mock_message("+911111111111", "Tell me about Goa package price")
    assert isinstance(res, dict)
    assert "bot_response" in res
    assert "Goa" in res["bot_response"]
    assert "15,000" in res["bot_response"]

    # Another user has separate session and gets their own package context
    res2 = await handler.handle_mock_message("+912222222222", "Tell me about Kerala package")
    assert "Kerala" in res2["bot_response"]
    assert "Goa" not in res2["bot_response"]


@pytest.mark.asyncio
async def test_duplicate_message_id_ignored():
    handler = MessageHandler()
    handler.client.mock_mode = True

    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "id": "wamid.dup123",
                                    "from": "+919999990000",
                                    "text": {"body": "Tell me about Goa package"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    await handler.handle_webhook_payload(payload)
    await handler.handle_webhook_payload(payload)

    sent = handler.client.get_mock_messages()
    assert len(sent) == 1
