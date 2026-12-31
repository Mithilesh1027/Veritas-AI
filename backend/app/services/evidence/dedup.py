"""Evidence deduplication.

1. Same page (same canonical URL / demo id): merged into one item that remembers every query that found it.
2. Near-duplicates (syndicated or lightly edited copies): kept but flagged POSSIBLE_DUPLICATE with the similarity and
   a pointer to the earlier item, so later analysis does not count them as independent sources.
Lexical Jaccard similarity only; embedding-based independence analysis comes later (Step 14)."""
from __future__ import annotations

import re

from .normalize import NormalizedEvidence

TITLE_THRESHOLD = 0.85
SNIPPET_THRESHOLD = 0.80
_STOP = {"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "has", "have", "will", "its", "said"}


def _toks(text: str) -> set[str]:
    text = re.sub(r"\s[-|–—]\s[^-|–—]{2,40}$", "", text.strip())  # drop a trailing " - Publisher" suffix
    return {t for t in re.findall(r"[a-z0-9₹]+", text.lower()) if len(t) >= 3 and t not in _STOP}


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def dedupe(items: list[NormalizedEvidence]) -> list[NormalizedEvidence]:
    merged: dict[str, NormalizedEvidence] = {}
    for it in items:
        cur = merged.get(it.key)
        if cur is None:
            merged[it.key] = it
            continue
        for q in it.matched_queries:
            if q not in cur.matched_queries:
                cur.matched_queries.append(q)
        if cur.published_at is None and it.published_at is not None:
            cur.published_at, cur.date_precision, cur.date_source = it.published_at, it.date_precision, it.date_source
        if not cur.snippet and it.snippet:
            cur.snippet = it.snippet
    out = list(merged.values())
    for i, it in enumerate(out):
        pool = [o for o in out[:i] if (o.kind == "FACT_CHECK") == (it.kind == "FACT_CHECK") and o.duplicate_of is None]
        t_it, s_it = _toks(it.title), _toks(it.snippet)
        best: tuple[float, str, NormalizedEvidence] | None = None
        for o in pool:
            ts = jaccard(t_it, _toks(o.title))
            ss = jaccard(s_it, _toks(o.snippet)) if len(s_it) >= 8 else 0.0
            if ts >= TITLE_THRESHOLD and (best is None or ts > best[0]):
                best = (ts, "TITLE_SIMILARITY", o)
            if ss >= SNIPPET_THRESHOLD and (best is None or ss > best[0]):
                best = (ss, "SNIPPET_SIMILARITY", o)
        if best:
            it.duplicate_similarity, it.duplicate_reason, it.duplicate_of = round(best[0], 2), best[1], best[2].key
    return out
