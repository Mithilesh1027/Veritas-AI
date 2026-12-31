"""MockSearchProvider: serves a small FIXED, clearly fictional demo corpus. Every result is flagged is_demo=True
and has no URL. It matches on text overlap only; it never generates content for a query."""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .base import RawResult, ResultKind, SearchOptions, SearchProvider

DATA = Path(__file__).resolve().parents[2] / "data" / "demo_evidence.json"
_STOP = {"the", "and", "for", "will", "that", "this", "with", "from", "are", "was", "were", "has", "have", "had",
         "not", "its", "but", "all", "any", "can", "may", "per", "site", "gov", "false", "fact", "check", "denied",
         "clarification"}


@lru_cache
def load_corpus() -> dict[str, list[dict[str, Any]]]:
    return json.loads(DATA.read_text(encoding="utf-8"))


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= 3 and t not in _STOP}


def match_entries(query: str, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    q = re.sub(r"\bsite:\S+", " ", query)
    qt = tokens(q)
    if not qt:
        return []
    need = max(2, math.ceil(0.6 * len(qt)))
    scored = []
    for e in entries:
        overlap = len(qt & tokens(e["title"] + " " + e["snippet"]))
        if overlap >= need:
            scored.append((-overlap, e["id"], e))
    return [e for _, _, e in sorted(scored, key=lambda x: (x[0], x[1]))]


class MockSearchProvider(SearchProvider):
    name = "mock-demo"
    is_demo = True

    def search(self, query: str, options: SearchOptions | None = None, kind: ResultKind = "WEB") -> list[RawResult]:
        o = options or SearchOptions()
        if "site:" in query:  # demo domains are not real TLDs, so domain-restricted queries match nothing
            return []
        out = []
        for e in match_entries(query, load_corpus()["documents"])[: o.max_results]:
            if kind == "NEWS" and e["kind"] != "NEWS":
                continue
            out.append(RawResult(
                title=e["title"], url=None, snippet=e["snippet"], published_raw=e["published"],
                publisher=e["publisher"], hostname=e["domain"], result_kind=e["kind"], provider=self.name,
                is_demo=True, extra={"demo_id": e["id"]}))
        return out
