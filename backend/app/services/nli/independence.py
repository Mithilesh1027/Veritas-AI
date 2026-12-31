"""Source-independence analysis.

Several articles are not several independent confirmations if they are the same
reporting republished.  Evidence items are linked (union-find) when

1. **same publisher** - identical registered domain (or identical source_name when no URL);
2. **citation lineage** - one item lists the other's URL or evidence_id in ``cites``;
3. **near-duplicate text** - 5-word-shingle containment
   ``|A ∩ B| / min(|A|, |B|) >= duplicate_containment_threshold`` (syndication / rewrites
   that keep long verbatim spans).

Each connected component is one *independent source cluster*.  The decision engine lets a
cluster count once (its strongest member's weight), so duplicates cannot inflate support.

Limits (also reported): shared upstream sources that are neither cited nor textually
similar (e.g. two outlets paraphrasing the same unnamed press release) cannot be detected.
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from .config import Config
from .schema import EvidenceAnalysis, EvidenceItem
from .text_utils import containment, normalize_url, shingles


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)   # smallest index is the root -> stable ids


def _publisher_key(item: EvidenceItem, analysis: EvidenceAnalysis):
    if analysis.domain:
        return ("domain", analysis.domain)
    if item.source_name and item.source_name.strip():
        return ("name", item.source_name.strip().lower())
    return None


def assign_clusters(pairs: Sequence[Tuple[EvidenceItem, EvidenceAnalysis]], cfg: Config
                    ) -> Dict[str, List[str]]:
    """Assign ``analysis.cluster_id`` in place.  Returns {cluster_id: [edge reasons]}."""
    n = len(pairs)
    uf = _UnionFind(n)
    edges: List[Tuple[int, int, str]] = []
    keys = [_publisher_key(i, a) for i, a in pairs]
    shingle_sets = [shingles(i.text, cfg.shingle_size) for i, _ in pairs]
    by_url = {normalize_url(i.source_url): idx for idx, (i, _) in enumerate(pairs) if i.source_url}
    by_id = {i.evidence_id: idx for idx, (i, _) in enumerate(pairs)}

    for a in range(n):
        ia, aa = pairs[a]
        for b in range(a + 1, n):
            ib, ab = pairs[b]
            if keys[a] is not None and keys[a] == keys[b]:
                edges.append((a, b, f"{ia.evidence_id} and {ib.evidence_id} share publisher {keys[a][1]}"))
            c = containment(shingle_sets[a], shingle_sets[b])
            if c >= cfg.duplicate_containment_threshold:
                edges.append((a, b, f"{ia.evidence_id} and {ib.evidence_id} are near-duplicates "
                                    f"({cfg.shingle_size}-gram containment {c:.3f} >= "
                                    f"{cfg.duplicate_containment_threshold:g})"))
    for idx, (item, _) in enumerate(pairs):
        for ref in item.cites:
            tgt = by_id.get(ref, by_url.get(normalize_url(ref)))
            if tgt is not None and tgt != idx:
                edges.append((idx, tgt, f"{item.evidence_id} cites {pairs[tgt][0].evidence_id}"))

    for a, b, _ in edges:
        uf.union(a, b)
    roots = sorted({uf.find(i) for i in range(n)})
    cid_of_root = {r: f"C{k + 1}" for k, r in enumerate(roots)}
    reasons: Dict[str, List[str]] = {cid: [] for cid in cid_of_root.values()}
    for idx, (_, analysis) in enumerate(pairs):
        analysis.cluster_id = cid_of_root[uf.find(idx)]
    for a, b, why in edges:
        cid = cid_of_root[uf.find(a)]
        if why not in reasons[cid]:
            reasons[cid].append(why)
    return reasons
