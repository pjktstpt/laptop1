"""Rate limiting for API and WhatsApp endpoints."""
import time
from collections import defaultdict
from threading import Lock
from typing import Dict, Tuple
import structlog

logger = structlog.get_logger(__name__)


class InMemoryRateLimiter:
    """Simple sliding-window / fixed-window rate limiter."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._store: Dict[str, Tuple[int, float]] = defaultdict(lambda: (0, time.time()))
        self._lock = Lock()

    def is_allowed(self, key: str) -> bool:
        with self._lock:
            count, window_start = self._store[key]
            now = time.time()

            if now - window_start > self.window_seconds:
                self._store[key] = (1, now)
                return True

            if count >= self.max_requests:
                logger.warning("Rate limit exceeded", key=key, count=count)
                return False

            self._store[key] = (count + 1, window_start)
            return True

    def reset(self, key: str) -> None:
        with self._lock:
            if key in self._store:
                del self._store[key]


# Global rate limiters
whatsapp_limiter = InMemoryRateLimiter(max_requests=20, window_seconds=60)
api_limiter = InMemoryRateLimiter(max_requests=120, window_seconds=60)
