"""6. Source independence: collapse sources that share an owner/domain, copy, or cite each other."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Mapping, Sequence, Tuple

from .copy_detection import CopyMatch
from .models import Evidence, Source


def _dom(d: str) -> str:
    d = (d or "").lower().strip()
    return d[4:] if d.startswith("www.") else d


@dataclass
class IndependenceReport:
    groups: List[FrozenSet[str]]
    links: List[Tuple[str, str, str]]            # (source_a, source_b, reason)
    raw_sources: int
    effective_sources: int
    group_of: Dict[str, int] = field(default_factory=dict)

    @property
    def ratio(self) -> float:
        return self.effective_sources / self.raw_sources if self.raw_sources else 0.0


class IndependenceAnalyzer:
    def analyze(self, sources: Mapping[str, Source], evidence: Sequence[Evidence],
                copies: Sequence[CopyMatch] = ()) -> IndependenceReport:
        used = sorted({e.source_id for e in evidence})
        parent = {s: s for s in used}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        links: List[Tuple[str, str, str]] = []

        def link(a, b, why):
            if a in parent and b in parent and a != b:
                links.append((a, b, why))
                parent[find(a)] = find(b)

        for i, a in enumerate(used):
            for b in used[i + 1:]:
                sa, sb = sources.get(a), sources.get(b)
                if not sa or not sb:
                    continue
                if sa.owner and sa.owner == sb.owner:
                    link(a, b, "same_owner")
                elif sa.domain and _dom(sa.domain) == _dom(sb.domain):
                    link(a, b, "same_domain")

        by_id: Dict[str, Evidence] = {e.id: e for e in evidence}
        for m in copies:
            o, c = by_id.get(m.original_id), by_id.get(m.copy_id)
            if o and c:
                link(c.source_id, o.source_id, "copied_content")
        for e in evidence:
            for cited in e.cites:
                target = by_id[cited].source_id if cited in by_id else cited
                link(e.source_id, target, "citation")

        buckets: Dict[str, set] = {}
        for s in used:
            buckets.setdefault(find(s), set()).add(s)
        groups = [frozenset(v) for v in buckets.values()]
        groups.sort(key=lambda g: sorted(g))
        group_of = {s: i for i, g in enumerate(groups) for s in g}
        return IndependenceReport(groups, links, len(used), len(groups), group_of)
