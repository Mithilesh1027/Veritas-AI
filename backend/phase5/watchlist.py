"""7. Watchlists: keyword/phrase, claim, source and narrative-cluster triggers."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from .models import Item, Severity


@dataclass
class Watchlist:
    id: str
    name: str
    keywords: Sequence[str] = ()
    exclude: Sequence[str] = ()
    claim_ids: Sequence[str] = ()
    source_ids: Sequence[str] = ()
    cluster_ids: Sequence[str] = ()
    severity: Severity = Severity.MEDIUM
    enabled: bool = True


@dataclass(frozen=True)
class WatchMatch:
    watchlist_id: str
    severity: Severity
    reasons: tuple


def _phrase(p: str) -> "re.Pattern":
    return re.compile(r"(?<!\w)" + re.escape(p.lower()) + r"(?!\w)")


class WatchlistManager:
    def __init__(self) -> None:
        self._lists: Dict[str, Watchlist] = {}

    def add(self, wl: Watchlist) -> None:
        self._lists[wl.id] = wl

    def remove(self, wl_id: str) -> bool:
        return self._lists.pop(wl_id, None) is not None

    def get(self, wl_id: str) -> Optional[Watchlist]:
        return self._lists.get(wl_id)

    def all(self) -> List[Watchlist]:
        return list(self._lists.values())

    def match(self, item: Item, cluster_id: Optional[str] = None) -> List[WatchMatch]:
        text = (item.text or "").lower()
        out = []
        for wl in self._lists.values():
            if not wl.enabled or any(_phrase(x).search(text) for x in wl.exclude):
                continue
            reasons = [f"keyword:{k}" for k in wl.keywords if _phrase(k).search(text)]
            if item.claim_id and item.claim_id in wl.claim_ids:
                reasons.append(f"claim:{item.claim_id}")
            if item.source_id and item.source_id in wl.source_ids:
                reasons.append(f"source:{item.source_id}")
            if cluster_id and cluster_id in wl.cluster_ids:
                reasons.append(f"cluster:{cluster_id}")
            if reasons:
                out.append(WatchMatch(wl.id, wl.severity, tuple(reasons)))
        return out
