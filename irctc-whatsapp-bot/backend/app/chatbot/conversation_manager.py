"""Conversation session manager with Redis storage and in-memory fallback."""
from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import structlog

from app.config import get_settings

logger = structlog.get_logger(__name__)

SESSION_TTL_SECONDS = 24 * 60 * 60  # 24 hours
MAX_HISTORY_MESSAGES = 10


class ConversationManager:
    """Manages per-user WhatsApp conversation sessions with strict user isolation."""

    def __init__(
        self,
        redis_url: Optional[str] = None,
        ttl_seconds: int = SESSION_TTL_SECONDS,
        redis_client: Any = None,
    ) -> None:
        settings = get_settings()
        self.redis_url = redis_url or settings.redis_url
        self.ttl_seconds = ttl_seconds
        self._redis_client = redis_client
        self._redis_unavailable = False
        self._memory_sessions: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    def _session_key(phone: str) -> str:
        return f"irctc:session:{phone.strip()}"

    @staticmethod
    def _default_session(phone: str) -> Dict[str, Any]:
        return {
            "phone": phone,
            "selected_package_id": None,
            "selected_package_name": None,
            "history": [],
            "message_count": 0,
            "last_matches": [],
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    async def _get_redis(self) -> Any:
        if self._redis_client is not None:
            return self._redis_client
        if self._redis_unavailable:
            return None
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=0.3,
                socket_timeout=0.5,
            )
            await client.ping()
            self._redis_client = client
            return client
        except Exception as exc:
            logger.warning("Redis unavailable for sessions, using in-memory fallback", error=str(exc))
            self._redis_unavailable = True
            return None

    async def _save_session(self, phone: str, session: Dict[str, Any]) -> None:
        session["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._memory_sessions[phone] = deepcopy(session)

        redis_client = await self._get_redis()
        if redis_client is not None:
            try:
                await redis_client.set(
                    self._session_key(phone),
                    json.dumps(session),
                    ex=self.ttl_seconds,
                )
            except Exception as exc:
                logger.warning("Failed writing session to Redis, keeping in-memory copy", error=str(exc))

    async def get_session(self, phone: str) -> Dict[str, Any]:
        """Retrieve existing session for phone or initialize a new one."""
        redis_client = await self._get_redis()
        if redis_client is not None:
            try:
                raw = await redis_client.get(self._session_key(phone))
                if raw:
                    data = json.loads(raw)
                    self._memory_sessions[phone] = deepcopy(data)
                    return data
            except Exception as exc:
                logger.warning("Failed reading session from Redis", error=str(exc))

        if phone not in self._memory_sessions:
            self._memory_sessions[phone] = self._default_session(phone)
        return deepcopy(self._memory_sessions[phone])

    async def set_package(
        self, phone: str, package_id: Any, package_name: str = ""
    ) -> None:
        """Bind a package context to the user's session."""
        session = await self.get_session(phone)
        session["selected_package_id"] = package_id
        session["selected_package_name"] = package_name
        session["last_matches"] = []
        await self._save_session(phone, session)

    async def get_current_package(self, phone: str) -> Optional[Dict[str, Any]]:
        """Return currently selected package info if set."""
        session = await self.get_session(phone)
        pkg_id = session.get("selected_package_id")
        if pkg_id is None:
            return None
        return {
            "package_id": pkg_id,
            "package_name": session.get("selected_package_name") or "",
        }

    async def set_clarification_options(
        self, phone: str, matches: List[Dict[str, Any]]
    ) -> None:
        """Persist candidate packages while awaiting user clarification."""
        session = await self.get_session(phone)
        session["last_matches"] = matches[:5]
        await self._save_session(phone, session)

    async def add_message(self, phone: str, user_msg: str, bot_msg: str) -> None:
        """Append a user/bot turn and retain the most recent 10 message pairs."""
        session = await self.get_session(phone)
        history = list(session.get("history", []))
        history.append(
            {
                "user": user_msg,
                "bot": bot_msg,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        session["history"] = history[-MAX_HISTORY_MESSAGES:]
        session["message_count"] = int(session.get("message_count", 0)) + 1
        await self._save_session(phone, session)

    async def get_history(self, phone: str) -> List[Dict[str, Any]]:
        """Return up to the last 10 message pairs for the given user."""
        session = await self.get_session(phone)
        return list(session.get("history", []))[-MAX_HISTORY_MESSAGES:]

    async def clear_session(self, phone: str) -> None:
        """Clear all session state for the user."""
        self._memory_sessions.pop(phone, None)
        redis_client = await self._get_redis()
        if redis_client is not None:
            try:
                await redis_client.delete(self._session_key(phone))
            except Exception as exc:
                logger.warning("Failed deleting session from Redis", error=str(exc))
