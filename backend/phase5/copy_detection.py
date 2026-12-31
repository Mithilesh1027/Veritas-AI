"""5. Source-copy detection: shingle Jaccard/containment + simhash, with direction by publish time."""
from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Sequence, Set, Tuple

from .models import Evidence
from .text_utils import tokenize


def shingles(text: str, k: int = 4) -> Set[str]:
    toks = tokenize(text, drop_stop=False)
    if len(toks) < k:
        k = max(1, len(toks))
    return {" ".join(toks[i:i + k]) for i in range(len(toks) - k + 1)} if toks else set()


def simhash(text: str, bits: int = 64) -> int:
    v = [0] * bits
    for t in tokenize(text, drop_stop=False):
        h = int.from_bytes(hashlib.md5(t.encode()).digest()[:8], "big")
        for i in range(bits):
            v[i] += 1 if (h >> i) & 1 else -1
    return sum(1 << i for i in range(bits) if v[i] > 0)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


@dataclass(frozen=True)
class CopyMatch:
    original_id: str
    copy_id: str
    jaccard: float
    containment: float      # share of the copy's shingles found in the original
    kind: str               # verbatim | near_duplicate | derivative
    direction_known: bool


class CopyDetector:
    def __init__(self, k: int = 4, verbatim: float = 0.85, near_duplicate: float = 0.5,
                 derivative: float = 0.7) -> None:
        self.k, self.verbatim, self.near, self.derivative = k, verbatim, near_duplicate, derivative

    def detect(self, items: Sequence[Evidence]) -> List[CopyMatch]:
        sh = [shingles(i.text, self.k) for i in items]
        index: Dict[str, List[int]] = defaultdict(list)
        for n, s in enumerate(sh):
            for g in s:
                index[g].append(n)
        pairs: Set[Tuple[int, int]] = set()
        for ids in index.values():
            for x in range(len(ids)):
                for y in range(x + 1, len(ids)):
                    pairs.add((ids[x], ids[y]))
        out = []
        for a, b in sorted(pairs):
            m = self._compare(items[a], sh[a], items[b], sh[b])
            if m:
                out.append(m)
        return out

    def _compare(self, a: Evidence, sa: Set[str], b: Evidence, sb: Set[str]):
        inter = len(sa & sb)
        if not inter:
            return None
        jac = inter / len(sa | sb)
        known = bool(a.published_at and b.published_at and a.published_at != b.published_at)
        if known:
            orig, cp = (a, b) if a.published_at < b.published_at else (b, a)
        else:
            orig, cp = (a, b) if a.id <= b.id else (b, a)
        s_cp = sb if cp is b else sa
        s_or = sa if orig is a else sb
        cont = len(s_cp & s_or) / len(s_cp)
        if jac >= self.verbatim:
            kind = "verbatim"
        elif jac >= self.near:
            kind = "near_duplicate"
        elif cont >= self.derivative:
            kind = "derivative"
        else:
            return None
        return CopyMatch(orig.id, cp.id, round(jac, 4), round(cont, 4), kind, known)
