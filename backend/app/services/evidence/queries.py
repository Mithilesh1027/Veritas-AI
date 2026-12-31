"""Query generation. Each claim gets SUPPORT queries (wording close to the claim), SKEPTIC queries (words that
surface denials, corrections and fact-checks) and, where it applies, an OFFICIAL domain query.

Important: the mode says HOW a result was found, not what it says. A page found by a skeptic query is not
automatically contradicting evidence; stance is judged later (Phase 4)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.services.claim_detection.gazetteer import INDIA_PLACES

Mode = Literal["SUPPORT", "SKEPTIC", "OFFICIAL", "FACT_CHECK"]
_STOP = {"the", "a", "an", "of", "to", "in", "on", "at", "for", "from", "by", "with", "and", "or", "will", "would", "is",
         "are", "was", "were", "be", "been", "has", "have", "had", "that", "which", "who", "it", "its", "this", "as",
         "said", "says", "also", "not", "but", "than", "then", "their", "his", "her", "they", "he", "she", "we"}


@dataclass
class ClaimInput:
    text: str
    claim_type: str = "OTHER"
    canonical: dict[str, Any] = field(default_factory=dict)
    entities: list[dict[str, Any]] = field(default_factory=list)
    locations: list[dict[str, Any]] = field(default_factory=list)
    dates: list[dict[str, Any]] = field(default_factory=list)
    numbers: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class SearchQuery:
    id: str
    text: str
    mode: Mode
    method: Literal["claim", "news", "domain", "factcheck"]
    purpose: str
    domain: str | None = None


def keywords(c: ClaimInput, limit: int = 12) -> str:
    terms: list[str] = []
    seen_words: set[str] = set()

    def add(term: str | None) -> None:
        if not term:
            return
        term = re.sub(r"\s+", " ", term).strip(" .,;:")
        words = [w.lower() for w in term.split()]
        if not term or all(w in seen_words or w in _STOP for w in words):
            return
        if sum(len(t.split()) for t in terms) + len(words) > limit:
            return
        terms.append(term)
        seen_words.update(words)

    for e in c.entities:
        add(e["text"])
    for l in c.locations:
        add(l["text"])
    cn = c.canonical or {}
    add(cn.get("subject"))
    add(cn.get("object"))
    for n in c.numbers:
        if n["kind"] in ("AMOUNT", "PERCENT"):
            add(n["raw"])
        elif n.get("unit"):
            add(f"{n['raw']} {n['unit']}")
    for d in c.dates:
        if d["kind"] in ("YEAR", "MONTH_YEAR", "FULL", "FISCAL_YEAR"):
            add(d["raw"])
    for w in re.findall(r"[A-Za-z0-9₹$%][\w₹$%,.-]*", c.text):
        if w.lower() not in _STOP and len(w) > 2:
            add(w.strip(".,"))
    return " ".join(terms)


def _trim(text: str, max_words: int = 40) -> str:
    return " ".join(text.split()[:max_words])[:300]


def wants_official(c: ClaimInput) -> str | None:
    """Return a government domain suffix to search, or None. Only India is supported for now."""
    india = any(l["text"] in INDIA_PLACES for l in c.locations)
    gov_topic = c.claim_type in ("POLICY", "POLITICAL", "ECONOMIC") or "government" in c.text.lower()
    return "gov.in" if india and gov_topic else None


def generate_queries(c: ClaimInput, max_queries: int = 6) -> list[SearchQuery]:
    kw = keywords(c) or _trim(c.text, 12)
    cands: list[SearchQuery] = [
        SearchQuery("", _trim(c.text), "SUPPORT", "claim", "Search for the claim in its own words"),
        SearchQuery("", kw, "SUPPORT", "news", "Search recent news using the claim's key terms"),
        SearchQuery("", f"{kw} false", "SKEPTIC", "news", "Look for reports calling the claim false"),
        SearchQuery("", f"{kw} fact check", "SKEPTIC", "claim", "Look for fact-check articles about the claim"),
        SearchQuery("", f"{kw} denied clarification", "SKEPTIC", "news", "Look for denials, corrections or clarifications"),
    ]
    dom = wants_official(c)
    if dom:
        cands.append(SearchQuery("", kw, "OFFICIAL", "domain", f"Look for official statements on {dom}", dom))
    out: list[SearchQuery] = []
    seen: set[tuple[str, str]] = set()
    for q in cands:
        key = (q.text.lower(), q.domain or "")
        if key in seen or not q.text.strip():
            continue
        seen.add(key)
        out.append(q)
        if len(out) >= max(1, max_queries):
            break
    return [SearchQuery(f"q{i + 1}", q.text, q.mode, q.method, q.purpose, q.domain) for i, q in enumerate(out)]


def factcheck_query(c: ClaimInput) -> SearchQuery:
    return SearchQuery("fc", _trim(c.text, 60), "FACT_CHECK", "factcheck", "Search existing fact-check databases")
