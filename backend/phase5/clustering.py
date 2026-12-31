"""4. Narrative clustering: incremental bag-of-words cosine clustering of claims/items."""
from __future__ import annotations

import math
from collections import Counter
from typing import Dict, List, Optional

from .text_utils import tokenize


def _cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


class NarrativeClusterer:
    def __init__(self, threshold: float = 0.35) -> None:
        self.threshold = threshold
        self._centroids: Dict[str, Counter] = {}
        self._members: Dict[str, List[str]] = {}
        self._of: Dict[str, str] = {}
        self._next = 1

    def add(self, doc_id: str, text: str) -> str:
        if doc_id in self._of:
            return self._of[doc_id]
        vec = Counter(tokenize(text))
        cid = self._best(vec)
        if cid is None:
            cid = f"N{self._next}"
            self._next += 1
            self._centroids[cid], self._members[cid] = Counter(), []
        self._centroids[cid].update(vec)
        self._members[cid].append(doc_id)
        self._of[doc_id] = cid
        return cid

    def _best(self, vec: Counter) -> Optional[str]:
        best, best_s = None, self.threshold
        for cid, cen in self._centroids.items():
            s = _cosine(vec, cen)
            if s >= best_s:
                best, best_s = cid, s
        return best

    def match(self, text: str) -> Optional[str]:
        """Which existing cluster would this text join? (does not modify state)"""
        return self._best(Counter(tokenize(text)))

    def cluster_of(self, doc_id: str) -> Optional[str]:
        return self._of.get(doc_id)

    def clusters(self) -> Dict[str, List[str]]:
        return {k: list(v) for k, v in self._members.items()}

    def label(self, cluster_id: str, n: int = 3) -> str:
        return " ".join(t for t, _ in self._centroids[cluster_id].most_common(n))

    def top(self, n: int = 5) -> List[dict]:
        ranked = sorted(self._members.items(), key=lambda kv: -len(kv[1]))[:n]
        return [{"id": cid, "size": len(m), "label": self.label(cid)} for cid, m in ranked]

    def consolidate(self) -> int:
        """Merge clusters whose centroids became similar. Returns number of merges."""
        merges, changed = 0, True
        while changed:
            changed = False
            ids = list(self._centroids)
            for i, a in enumerate(ids):
                for b in ids[i + 1:]:
                    if _cosine(self._centroids[a], self._centroids[b]) >= self.threshold:
                        self._centroids[a].update(self._centroids.pop(b))
                        moved = self._members.pop(b)
                        self._members[a].extend(moved)
                        for d in moved:
                            self._of[d] = a
                        merges += 1
                        changed = True
                        break
                if changed:
                    break
        return merges
