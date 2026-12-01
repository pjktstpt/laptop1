"""WhatsApp message handler - orchestrates the full chatbot pipeline."""
import inspect
from datetime import datetime, timezone
from typing import Any, Dict, Optional
import structlog

from app.config import get_settings
from app.whatsapp.whatsapp_client import WhatsAppClient
from app.whatsapp.message_templates import (
    WELCOME_MESSAGE,
    HELP_MESSAGE,
    PACKAGE_NOT_FOUND,
    ERROR_MESSAGE,
    CLARIFICATION_REQUEST,
    PACKAGE_LIST_ITEM,
    INFO_NOT_AVAILABLE,
)
from app.chatbot.intent_detector import IntentDetector
from app.chatbot.package_matcher import PackageMatcher

logger = structlog.get_logger(__name__)
settings = get_settings()


class _FallbackConversationManager:
    """In-memory fallback used until app.chatbot.conversation_manager is available."""

    def __init__(self) -> None:
        self._sessions: Dict[str, Dict[str, Any]] = {}

    async def get_session(self, user_id: str) -> Dict[str, Any]:
        return self._sessions.setdefault(
            user_id,
            {"selected_package_id": None, "selected_package_name": None, "history": [], "message_count": 0},
        )

    async def set_package(self, user_id: str, package_id: Any, package_name: str = "") -> None:
        session = await self.get_session(user_id)
        session["selected_package_id"] = package_id
        session["selected_package_name"] = package_name

    async def add_message(self, user_id: str, user_text: str, bot_text: str) -> None:
        session = await self.get_session(user_id)
        session["history"].append({"user": user_text, "bot": bot_text})
        session["history"] = session["history"][-10:]
        session["message_count"] += 1


class MessageHandler:
    def __init__(self):
        self.client = WhatsAppClient()
        self.intent_detector = IntentDetector(mock_mode=settings.mock_mode)
        self.package_matcher = PackageMatcher(mock_mode=settings.mock_mode)
        self._processed_ids: set = set()
        self._fallback_conv = _FallbackConversationManager()

        self.conversation_manager = self._load_optional(
            "app.chatbot.conversation_manager", "ConversationManager"
        ) or self._fallback_conv
        self.retrieval_engine = self._load_optional(
            "app.chatbot.retrieval_engine", "HybridRetrievalEngine"
        )
        self.answer_generator = self._load_optional(
            "app.chatbot.answer_generator", "AnswerGenerator"
        )
        self.answer_validator = self._load_optional(
            "app.chatbot.answer_validator", "AnswerValidator"
        )

    @staticmethod
    def _load_optional(module_path: str, class_name: str) -> Optional[Any]:
        try:
            mod = __import__(module_path, fromlist=[class_name])
            cls = getattr(mod, class_name)
            return cls()
        except Exception:
            return None

    async def handle_webhook_payload(self, payload: dict) -> None:
        try:
            entry = payload.get("entry", [{}])[0]
            changes = entry.get("changes", [{}])[0]
            value = changes.get("value", {})
            messages = value.get("messages", [])

            for msg in messages:
                await self._process_message(msg)
        except Exception as e:
            logger.error("Webhook payload error", error=str(e))

    async def _process_message(self, msg: dict) -> None:
        msg_id = msg.get("id", "")
        if msg_id and msg_id in self._processed_ids:
            logger.info("Duplicate message ignored", msg_id=msg_id)
            return
        if msg_id:
            self._processed_ids.add(msg_id)

        sender = msg.get("from", "")
        text = msg.get("text", {}).get("body", "").strip()

        if not text:
            return

        logger.info("Processing message", sender=sender, text=text[:50])

        try:
            response = await self._generate_response(sender, text)
            await self.client.send_text_message(sender, response)
        except Exception as e:
            logger.error("Message processing failed", error=str(e), sender=sender)
            await self.client.send_text_message(sender, ERROR_MESSAGE)

    async def _maybe_await(self, val: Any) -> Any:
        if inspect.isawaitable(val):
            return await val
        return val

    async def _handle_package_list_query(self, text: str) -> Optional[str]:
        """Handle 'LIST', 'all packages', or origin-filtered package list requests."""
        import re as _re
        lower = text.lower().strip()
        is_list_cmd = lower in ("list", "packages", "show packages", "all packages")
        is_list_phrase = bool(
            _re.search(
                r"\b(all\s+pac?k?a?g?e?s?|pac?k?a?g?e?\s+list|available\s+(tours|packages)|origin\s+is\s+\w+|tours\s+from\s+\w+|packages\s+from\s+\w+)\b",
                lower,
            )
        )
        if not (is_list_cmd or is_list_phrase):
            return None

        from app.chatbot.extracted_catalog import get_extracted_packages

        extracted = get_extracted_packages()
        origin_match = _re.search(r"(?:origin\s+is|from)\s+([a-z]+)", lower)
        origin_filter = origin_match.group(1) if origin_match else None

        if origin_filter:
            filtered = [
                p for p in extracted
                if origin_filter in (p.get("origin") or "").lower()
                or origin_filter in (p.get("name") or "").lower()
            ]
        else:
            filtered = extracted

        if not filtered:
            return (
                f"No packages found for origin *{origin_filter}* in the current catalog.\n"
                "Type *LIST* to see all available IRCTC Mumbai-origin packages."
            )

        header = (
            f"📦 *IRCTC Tourism Packages (Origin: {origin_filter.title()})* — {len(filtered)} found:\n\n"
            if origin_filter
            else f"📦 *Available IRCTC Tourism Packages* ({len(filtered)} total):\n\n"
        )
        lines = [header]
        for idx, p in enumerate(filtered[:20], 1):
            price = p.get("starting_price_inr")
            price_str = f"₹{int(price):,}/-" if price is not None else "Check site"
            lines.append(
                f"{idx}. *{p['name']}* (`{p['code']}`)\n"
                f"   ⏱️ {p.get('duration', 'N/A')} | 📍 {p.get('destination', 'N/A')} | 💰 {price_str}"
            )
        lines.append("\nReply with a *package name* or *package code* (e.g. `WMR195` or `Tirupati`) for full details.")
        return "\n".join(lines)

    async def _generate_response(self, sender: str, text: str) -> str:
        # Handle special commands
        if text.upper() in ("HELP", "MENU"):
            return HELP_MESSAGE
        if text.upper() in ("HI", "HELLO", "START", "NAMASTE"):
            session = await self._maybe_await(self.conversation_manager.get_session(sender))
            if session.get("message_count", 0) == 0:
                return WELCOME_MESSAGE

        list_response = await self._handle_package_list_query(text)
        if list_response is not None:
            await self._maybe_await(self.conversation_manager.add_message(sender, text, list_response))
            return list_response

        session = await self._maybe_await(self.conversation_manager.get_session(sender))
        current_package_id = session.get("selected_package_id")

        # Handle numeric selection from a previous clarification list
        if text.strip().isdigit() and session.get("last_matches"):
            idx = int(text.strip()) - 1
            last_matches = session.get("last_matches", [])
            if 0 <= idx < len(last_matches):
                pkg = last_matches[idx]
                current_package_id = pkg.get("id")
                await self._maybe_await(
                    self.conversation_manager.set_package(
                        sender, current_package_id, pkg.get("name", "")
                    )
                )
                await self._maybe_await(
                    self.conversation_manager.set_clarification_options(sender, [])
                )
                session = await self._maybe_await(self.conversation_manager.get_session(sender))

        # Detect intent
        intent_result = self.intent_detector.detect(text)

        # Allow switching if user names a new package explicitly while one is already selected
        if current_package_id and text.upper() != "NEW":
            probe = await self._maybe_await(
                self.package_matcher.match(
                    text,
                    entities=intent_result.extracted_entities,
                    session_package_id=None,
                )
            )
            if probe.matched_packages and (
                probe.match_strategy in ("exact_code", "destination", "fuzzy_name")
                and probe.confidence >= 0.75
            ):
                if probe.needs_clarification and len(probe.matched_packages) > 1:
                    await self._maybe_await(
                        self.conversation_manager.set_clarification_options(sender, probe.matched_packages)
                    )
                    items = ""
                    for i, p in enumerate(probe.matched_packages[:5], 1):
                        items += PACKAGE_LIST_ITEM.format(
                            num=i,
                            name=p.get("name", ""),
                            code=p.get("code") or p.get("package_code", ""),
                            destination=p.get("destination", ""),
                            category=p.get("category", "domestic"),
                        )
                    return CLARIFICATION_REQUEST.format(
                        count=len(probe.matched_packages), package_list=items
                    )
                new_pkg = probe.matched_packages[0]
                if str(new_pkg.get("id")) != str(current_package_id):
                    current_package_id = new_pkg.get("id")
                    await self._maybe_await(
                        self.conversation_manager.set_package(
                            sender, current_package_id, new_pkg.get("name", "")
                        )
                    )
                    session = await self._maybe_await(self.conversation_manager.get_session(sender))

        # Match package if not in context
        if not current_package_id or text.upper() == "NEW":
            match_result = await self._maybe_await(
                self.package_matcher.match(
                    text,
                    entities=intent_result.extracted_entities,
                    session_package_id=None if text.upper() == "NEW" else current_package_id,
                )
            )

            if match_result.needs_clarification and match_result.matched_packages:
                await self._maybe_await(
                    self.conversation_manager.set_clarification_options(sender, match_result.matched_packages)
                )
                items = ""
                for i, p in enumerate(match_result.matched_packages[:5], 1):
                    items += PACKAGE_LIST_ITEM.format(
                        num=i,
                        name=p.get("name", ""),
                        code=p.get("code") or p.get("package_code", ""),
                        destination=p.get("destination", ""),
                        category=p.get("category", "domestic"),
                    )
                return CLARIFICATION_REQUEST.format(
                    count=len(match_result.matched_packages), package_list=items
                )

            if match_result.matched_packages:
                pkg = match_result.matched_packages[0]
                current_package_id = pkg.get("id")
                await self._maybe_await(
                    self.conversation_manager.set_package(
                        sender, current_package_id, pkg.get("name", "")
                    )
                )
            else:
                return PACKAGE_NOT_FOUND.format(query=text[:50])

        # If full RAG components are available, invoke them; otherwise return mock summary
        if self.retrieval_engine and self.answer_generator and self.answer_validator:
            retrieval = await self._maybe_await(
                self.retrieval_engine.retrieve(
                    intent=intent_result.category,
                    package_id=current_package_id,
                    query=text,
                )
            )
            answer = await self._maybe_await(
                self.answer_generator.generate(
                    intent=intent_result,
                    retrieval_result=retrieval,
                    query=text,
                    conversation_history=session.get("history", []),
                )
            )
            validation = self.answer_validator.validate(answer, retrieval, current_package_id)
            if not validation.is_valid:
                logger.warning("Answer validation failed", issues=validation.issues)
                return INFO_NOT_AVAILABLE.format(
                    field=intent_result.category.value,
                    package_name=session.get("selected_package_name", "the selected package"),
                )
            await self._maybe_await(
                self.conversation_manager.add_message(sender, text, answer.text)
            )
            return answer.text

        pkg_name = session.get("selected_package_name") or str(current_package_id)
        fallback_reply = (
            f"Selected package: *{pkg_name}* (Intent: {intent_result.category.value}). "
            "RAG retrieval engine is initializing."
        )
        await self._maybe_await(
            self.conversation_manager.add_message(sender, text, fallback_reply)
        )
        return fallback_reply

    async def handle_mock_message(self, phone: str, message: str) -> dict:
        """Handle a mock message for testing."""
        response = await self._generate_response(phone, message)
        session = await self._maybe_await(self.conversation_manager.get_session(phone))
        return {
            "phone": phone,
            "user_message": message,
            "bot_response": response,
            "selected_package_id": session.get("selected_package_id"),
            "selected_package_name": session.get("selected_package_name"),
            "mock_mode": settings.mock_mode or not settings.whatsapp_enabled,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
