"""2. Claim timeline: ordered events per claim, with spread/velocity helpers."""
from __future__ import annotations

import bisect
import itertools
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Sequence, Tuple

from .models import ensure_utc, utcnow

KINDS = ("first_seen", "sighting", "evidence_added", "verdict_changed",
         "conflict_detected", "alert_raised", "review_resolved")


@dataclass(frozen=True)
class TimelineEvent:
    claim_id: str
    ts: datetime
    kind: str
    detail: dict = field(default_factory=dict, compare=False)


class ClaimTimeline:
    def __init__(self) -> None:
        self._events: Dict[str, List[Tuple[datetime, int, TimelineEvent]]] = {}
        self._seq = itertools.count()

    def record(self, claim_id: str, kind: str, ts: Optional[datetime] = None, **detail) -> TimelineEvent:
        ev = TimelineEvent(claim_id, ensure_utc(ts) or utcnow(), kind, detail)
        bisect.insort(self._events.setdefault(claim_id, []), (ev.ts, next(self._seq), ev))
        return ev

    def events(self, claim_id: str, kinds: Optional[Sequence[str]] = None,
               since: Optional[datetime] = None, until: Optional[datetime] = None) -> List[TimelineEvent]:
        since, until = ensure_utc(since), ensure_utc(until)
        return [e for _, _, e in self._events.get(claim_id, [])
                if (kinds is None or e.kind in kinds)
                and (since is None or e.ts >= since) and (until is None or e.ts <= until)]

    def first_seen(self, claim_id: str) -> Optional[datetime]:
        evs = self.events(claim_id)
        return evs[0].ts if evs else None

    def spread(self, claim_id: str, bucket: timedelta = timedelta(hours=1),
               kinds: Sequence[str] = ("sighting", "evidence_added")) -> List[Tuple[datetime, int]]:
        evs = self.events(claim_id, kinds=kinds)
        if not evs:
            return []
        start, counts = evs[0].ts, {}
        for e in evs:
            idx = int((e.ts - start) / bucket)
            counts[idx] = counts.get(idx, 0) + 1
        return [(start + i * bucket, counts.get(i, 0)) for i in range(max(counts) + 1)]

    def velocity(self, claim_id: str, window: timedelta = timedelta(hours=1),
                 now: Optional[datetime] = None) -> float:
        """Sightings/evidence per hour inside the trailing window."""
        now = ensure_utc(now) or utcnow()
        n = len(self.events(claim_id, kinds=("sighting", "evidence_added"), since=now - window, until=now))
        return n / (window.total_seconds() / 3600)
