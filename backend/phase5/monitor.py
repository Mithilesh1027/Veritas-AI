"""8. Background monitoring: polls feeds on an interval, de-dupes items, isolates failures."""
from __future__ import annotations

import logging
import threading
from collections import deque
from typing import Callable, Deque, Iterable, List, Optional, Set

from .models import Item

log = logging.getLogger("phase5.monitor")
Feed = Callable[[], Iterable[Item]]


class BackgroundMonitor:
    def __init__(self, feeds: List[Feed], handler: Callable[[Item], None],
                 interval: float = 60.0, max_seen: int = 10_000) -> None:
        self.feeds, self.handler, self.interval = feeds, handler, interval
        self._seen: Set[str] = set()
        self._order: Deque[str] = deque()
        self._max_seen = max_seen
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.stats = {"polls": 0, "items": 0, "duplicates": 0, "errors": 0, "last_error": None}

    def run_once(self) -> int:
        """Poll every feed once. Returns number of new items handled."""
        handled = 0
        self.stats["polls"] += 1
        for feed in self.feeds:
            try:
                items = list(feed())
            except Exception as exc:
                self._error(f"feed failed: {exc!r}")
                continue
            for item in items:
                if not self._mark_new(item.id):
                    self.stats["duplicates"] += 1
                    continue
                try:
                    self.handler(item)
                    handled += 1
                    self.stats["items"] += 1
                except Exception as exc:
                    self._error(f"handler failed on {item.id}: {exc!r}")
        return handled

    def _mark_new(self, item_id: str) -> bool:
        with self._lock:
            if item_id in self._seen:
                return False
            self._seen.add(item_id)
            self._order.append(item_id)
            while len(self._order) > self._max_seen:
                self._seen.discard(self._order.popleft())
            return True

    def _error(self, msg: str) -> None:
        self.stats["errors"] += 1
        self.stats["last_error"] = msg
        log.error(msg)

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="phase5-monitor", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.run_once()
            self._stop.wait(self.interval)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)
            self._thread = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())
