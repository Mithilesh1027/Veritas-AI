"""3. Claim history: immutable versioned snapshots, diffs and verdict-flip tracking."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from .models import Claim, utcnow


@dataclass(frozen=True)
class ClaimSnapshot:
    version: int
    claim_id: str
    ts: datetime
    text: str
    verdict: str
    confidence: float
    evidence_ids: Tuple[str, ...]
    actor: str = "system"
    note: str = ""


_FIELDS = ("text", "verdict", "confidence", "evidence_ids")


class ClaimHistory:
    def __init__(self) -> None:
        self._snaps: Dict[str, List[ClaimSnapshot]] = {}

    def record(self, claim: Claim, evidence_ids: Sequence[str] = (), actor: str = "system",
               note: str = "", force: bool = False, ts: Optional[datetime] = None) -> ClaimSnapshot:
        snaps = self._snaps.setdefault(claim.id, [])
        ids = tuple(sorted(evidence_ids))
        if snaps and not force:
            last = snaps[-1]
            if (last.text, last.verdict, last.confidence, last.evidence_ids) == (
                    claim.text, claim.verdict, claim.confidence, ids):
                return last
        snap = ClaimSnapshot(len(snaps) + 1, claim.id, ts or utcnow(), claim.text, claim.verdict,
                             claim.confidence, ids, actor, note)
        snaps.append(snap)
        return snap

    def versions(self, claim_id: str) -> List[ClaimSnapshot]:
        return list(self._snaps.get(claim_id, []))

    def latest(self, claim_id: str) -> Optional[ClaimSnapshot]:
        s = self._snaps.get(claim_id)
        return s[-1] if s else None

    def get(self, claim_id: str, version: int) -> ClaimSnapshot:
        return self._snaps[claim_id][version - 1]

    def diff(self, claim_id: str, a: int, b: int) -> Dict[str, tuple]:
        sa, sb = self.get(claim_id, a), self.get(claim_id, b)
        return {f: (getattr(sa, f), getattr(sb, f)) for f in _FIELDS if getattr(sa, f) != getattr(sb, f)}

    def verdict_changes(self, claim_id: str) -> List[Tuple[datetime, str, str]]:
        s = self._snaps.get(claim_id, [])
        return [(b.ts, a.verdict, b.verdict) for a, b in zip(s, s[1:]) if a.verdict != b.verdict]

    def flip_count(self, claim_id: str) -> int:
        return len(self.verdict_changes(claim_id))

    def to_json(self) -> str:
        return json.dumps({cid: [{**asdict(s), "ts": s.ts.isoformat(), "evidence_ids": list(s.evidence_ids)}
                                 for s in snaps] for cid, snaps in self._snaps.items()})

    @classmethod
    def from_json(cls, raw: str) -> "ClaimHistory":
        h = cls()
        for cid, snaps in json.loads(raw).items():
            h._snaps[cid] = [ClaimSnapshot(**{**s, "ts": datetime.fromisoformat(s["ts"]),
                                              "evidence_ids": tuple(s["evidence_ids"])}) for s in snaps]
        return h
