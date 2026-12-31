"""9. Alerts: severity, de-duplication window, escalation, pluggable sinks."""
from __future__ import annotations

import itertools
import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Dict, List, Optional

from .models import Severity, utcnow

log = logging.getLogger("phase5.alerts")


@dataclass
class Alert:
    id: str
    kind: str
    severity: Severity
    message: str
    created_at: datetime
    claim_id: Optional[str] = None
    watchlist_id: Optional[str] = None
    data: dict = field(default_factory=dict)
    acknowledged_by: Optional[str] = None

    @property
    def open(self) -> bool:
        return self.acknowledged_by is None


class LogSink:
    def __call__(self, alert: Alert) -> None:
        log.warning("ALERT[%s] %s: %s", alert.severity.name, alert.kind, alert.message)


class AlertManager:
    def __init__(self, sinks: Optional[List[Callable[[Alert], None]]] = None,
                 dedupe_window: timedelta = timedelta(hours=1),
                 clock: Callable[[], datetime] = utcnow) -> None:
        self.sinks = list(sinks or [])
        self.window, self.clock = dedupe_window, clock
        self._alerts: Dict[str, Alert] = {}
        self._last: Dict[tuple, Alert] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def raise_alert(self, kind: str, message: str, severity: Severity = Severity.MEDIUM,
                    claim_id: Optional[str] = None, watchlist_id: Optional[str] = None,
                    **data) -> Optional[Alert]:
        """Returns the new Alert, or None if suppressed as a duplicate (same key, not more severe)."""
        now = self.clock()
        key = (kind, claim_id, watchlist_id)
        with self._lock:
            prev = self._last.get(key)
            if prev and prev.open and now - prev.created_at < self.window and severity <= prev.severity:
                return None
            alert = Alert(f"A{next(self._ids)}", kind, severity, message, now, claim_id, watchlist_id, data)
            self._alerts[alert.id] = alert
            self._last[key] = alert
        for sink in self.sinks:
            try:
                sink(alert)
            except Exception:  # a broken sink must never break monitoring
                log.exception("alert sink failed")
        return alert

    def get(self, alert_id: str) -> Optional[Alert]:
        return self._alerts.get(alert_id)

    def open_alerts(self, min_severity: Severity = Severity.LOW) -> List[Alert]:
        found = [a for a in self._alerts.values() if a.open and a.severity >= min_severity]
        return sorted(found, key=lambda a: (-a.severity, a.created_at))

    def acknowledge(self, alert_id: str, by: str) -> bool:
        a = self._alerts.get(alert_id)
        if not a or not a.open:
            return False
        a.acknowledged_by = by
        return True

    def counts(self) -> Dict[str, int]:
        out = {s.name: 0 for s in Severity}
        for a in self.open_alerts():
            out[a.severity.name] += 1
        return out
