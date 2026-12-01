"""Alert system for sync failures, extraction failures, and service degradation."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional
import structlog

logger = structlog.get_logger(__name__)


@dataclass
class Alert:
    severity: str  # info | warning | critical
    category: str
    message: str
    details: Optional[dict] = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AlertManager:
    """Records and dispatches operational alerts."""

    def __init__(self, max_history: int = 200) -> None:
        self.max_history = max_history
        self._alerts: List[Alert] = []

    def emit(
        self,
        severity: str,
        category: str,
        message: str,
        details: Optional[dict] = None,
    ) -> Alert:
        alert = Alert(
            severity=severity,
            category=category,
            message=message,
            details=details,
        )
        self._alerts.append(alert)
        if len(self._alerts) > self.max_history:
            self._alerts = self._alerts[-self.max_history :]

        log_fn = logger.error if severity == "critical" else logger.warning
        log_fn("operational_alert", severity=severity, category=category, message=message, details=details)
        return alert

    def send_sync_failure_alert(self, error: str, sync_id: Optional[str] = None) -> Alert:
        return self.emit(
            severity="critical",
            category="sync_failure",
            message=f"Synchronization failed: {error}",
            details={"sync_id": sync_id},
        )

    def send_extraction_failure_alert(self, document_id: str, error: str) -> Alert:
        return self.emit(
            severity="warning",
            category="extraction_failure",
            message=f"Document extraction failed for {document_id}: {error}",
            details={"document_id": document_id},
        )

    def get_recent_alerts(self, limit: int = 50) -> List[Alert]:
        return list(reversed(self._alerts[-limit:]))


alert_manager = AlertManager()
