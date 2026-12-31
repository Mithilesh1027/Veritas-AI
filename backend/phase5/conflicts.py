"""12. Evidence conflict detection: stance, numeric and date disagreements."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .independence import IndependenceReport
from .models import Evidence, Severity, Source, Stance
from .text_utils import extract_dates, extract_numbers, tokenize


@dataclass(frozen=True)
class EvidenceConflict:
    kind: str                       # stance | numeric | date
    evidence_ids: Tuple[str, ...]
    severity: Severity
    detail: str


def _topic_overlap(a: str, b: str) -> float:
    ta = {t for t in tokenize(a) if not t.isdigit()}
    tb = {t for t in tokenize(b) if not t.isdigit()}
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


class ConflictDetector:
    def __init__(self, min_overlap: float = 0.3, number_tolerance: float = 0.01) -> None:
        self.min_overlap, self.tol = min_overlap, number_tolerance

    def detect(self, evidence: Sequence[Evidence], sources: Optional[Mapping[str, Source]] = None,
               independence: Optional[IndependenceReport] = None) -> List[EvidenceConflict]:
        sources = sources or {}
        out = self._stance(evidence, sources, independence)
        for i, a in enumerate(evidence):
            for b in evidence[i + 1:]:
                if a.source_id == b.source_id or _topic_overlap(a.text, b.text) < self.min_overlap:
                    continue
                out += self._numeric(a, b) + self._date(a, b)
        return out

    def _group(self, ev: Evidence, rep: Optional[IndependenceReport]):
        return rep.group_of.get(ev.source_id, ev.source_id) if rep else ev.source_id

    def _stance(self, evidence, sources, rep):
        sup = [e for e in evidence if e.stance == Stance.SUPPORTS]
        ref = [e for e in evidence if e.stance == Stance.REFUTES]
        if not sup or not ref:
            return []
        g_sup = {self._group(e, rep) for e in sup}
        g_ref = {self._group(e, rep) for e in ref}
        primary = any(sources.get(e.source_id) and sources[e.source_id].kind == "primary" for e in sup + ref)
        sev = Severity.HIGH if (primary or (len(g_sup) >= 2 and len(g_ref) >= 2)) else Severity.MEDIUM
        return [EvidenceConflict("stance", tuple(e.id for e in sup + ref), sev,
                                 f"{len(g_sup)} independent group(s) support vs {len(g_ref)} refute")]

    def _numeric(self, a: Evidence, b: Evidence):
        na, nb = extract_numbers(a.text), extract_numbers(b.text)
        if not na or not nb:
            return []
        close = lambda x, y: abs(x - y) <= self.tol * max(abs(x), abs(y), 1e-9)
        if any(close(x, y) for x in na for y in nb):
            return []
        return [EvidenceConflict("numeric", (a.id, b.id), Severity.MEDIUM,
                                 f"figures differ: {sorted(set(na))} vs {sorted(set(nb))}")]

    def _date(self, a: Evidence, b: Evidence):
        da, db = set(extract_dates(a.text)), set(extract_dates(b.text))
        if da and db and not (da & db):
            return [EvidenceConflict("date", (a.id, b.id), Severity.MEDIUM,
                                     f"dates differ: {sorted(da)} vs {sorted(db)}")]
        return []
