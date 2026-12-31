"""Checkability scoring, claim typing and importance. Every score exposes the signals behind it.

These are documented heuristics, NOT a learned model. Weights are additive and clamped to [0, 1].
"""
from __future__ import annotations

import re
from typing import Any

from .extractors import Attributes
from .lexicon import BASES, FINITE_FORMS, MODALS

CHECKABILITY_THRESHOLD = 0.5

_OPINION = re.compile(
    r"\b(i think|i believe|in my opinion|we believe|should|ought to|best|worst|beautiful|terrible|amazing|awful|"
    r"wonderful|hopefully|unfortunately|shocking|disgrace|deserves?|must)\b", re.I)
_SPECULATIVE = re.compile(r"\b(may|might|could|perhaps|possibly|probably|maybe)\b", re.I)
_FIRST_PERSON = re.compile(r"\b(I|my|me|we|our|us)\b")
_ACTORS = {"government", "ministry", "minister", "police", "court", "company", "authorities", "officials", "parliament",
           "commission", "agency", "council", "army", "university", "hospital", "bank", "party", "scientists",
           "researchers", "study", "survey", "report", "board", "department", "president"}


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9₹$%'-]+", text)


def has_factual_verb(text: str) -> bool:
    toks = [t.lower() for t in _words(text)]
    for i, t in enumerate(toks):
        if t in FINITE_FORMS or (i > 0 and toks[i - 1] in MODALS and t in BASES):
            return True
    return False


def checkability(text: str, attrs: Attributes) -> dict[str, Any]:
    signals: list[dict[str, Any]] = [{"name": "base", "weight": 0.10, "detail": "starting value"}]
    words = _words(text)
    toks = {w.lower() for w in words}

    def add(name: str, w: float, detail: str) -> None:
        signals.append({"name": name, "weight": w, "detail": detail})

    if attrs.entities or attrs.locations or toks & _ACTORS:
        add("named_actor_or_place", 0.20, "mentions a named entity, place, or institutional actor")
    if attrs.numbers or attrs.dates:
        add("numbers_or_dates", 0.20, "contains figures, amounts, or dates")
    if has_factual_verb(text):
        add("factual_verb", 0.25, "contains an action/reporting verb typical of factual statements")
    if 6 <= len(words) <= 60:
        add("sentence_length", 0.15, "6-60 words")
    if _OPINION.search(text):
        add("opinion_marker", -0.35, "opinion or normative wording")
    if text.rstrip().endswith("?"):
        add("question", -0.40, "is a question")
    if _SPECULATIVE.search(text):
        add("speculative", -0.15, "hedged or speculative wording")
    if _FIRST_PERSON.search(text):
        add("first_person", -0.25, "first-person voice")
    if "!" in text:
        add("exclamation", -0.15, "exclamatory")
    if len(words) < 4:
        add("too_short", -0.30, "fewer than 4 words")
    score = max(0.0, min(1.0, sum(s["weight"] for s in signals)))
    return {"score": round(score, 2), "signals": signals}


_TYPE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("HEALTH", re.compile(r"\b(vaccin\w*|disease|hospital\w*|patients?|cancer|covid\w*|virus|epidemic|health|medical|doctors?|infection\w*)\b", re.I)),
    ("SCIENTIFIC", re.compile(r"\b(study|studies|researchers?|scientists?|experiment\w*|journal|peer-reviewed|discover\w*)\b", re.I)),
    ("SPORTS", re.compile(r"\b(match|tournament|league|cup|ipl|wicket|goal|olympics?|champion\w*|coach|stadium)\b", re.I)),
    ("STATISTIC", re.compile(r"\b(percent|per cent|rate of|number of|increase[sd]?|decrease[sd]?|population|average|rose|fell)\b|%", re.I)),
    ("ECONOMIC", re.compile(r"\b(gdp|inflation|budget|tax\w*|market|economy|economic|investment|invest\w*|jobs|employment|wages|crore|lakh|rupees|dollars|revenue|trade|export\w*|import\w*)\b", re.I)),
    ("POLICY", re.compile(r"\b(scheme|policy|policies|law|bill|act|regulation\w*|subsid\w*|ministry|government|rules?)\b", re.I)),
    ("POLITICAL", re.compile(r"\b(election\w*|party|vote[sd]?|parliament|campaign|minister|opposition|assembly|mla|mp)\b", re.I)),
    ("EVENT", re.compile(r"\b(accident|attack|launched|opened|inaugurated|collapsed|arrested|killed|crash\w*|fire|protest\w*|announced|signed|approved)\b", re.I)),
]


def classify_claim(text: str, attrs: Attributes) -> tuple[str, list[str]]:
    for ctype, rx in _TYPE_RULES:
        hits = sorted({m.group().lower() for m in rx.finditer(text)})
        if hits:
            return ctype, hits
    if any(e["entity_type"] == "PERSON" for e in attrs.entities):
        return "PERSON", ["person entity"]
    if any(e["entity_type"] in ("ORG", "ACRONYM") for e in attrs.entities):
        return "ORGANIZATION", ["organization entity"]
    return "OTHER", []


_HIGH_STAKES = {"HEALTH", "POLITICAL", "POLICY", "ECONOMIC", "SCIENTIFIC"}


def importance(check: float, attrs: Attributes, claim_type: str, sentence_index: int, is_headline: bool) -> dict[str, Any]:
    specifics = len(attrs.entities) + len(attrs.numbers) + len(attrs.dates) + len(attrs.locations)
    parts = [
        {"name": "checkability", "weight": round(0.5 * check, 3), "detail": "0.5 x checkability"},
        {"name": "specificity", "weight": round(0.2 * min(1.0, specifics / 4), 3), "detail": "0.2 x min(1, entities+figures+dates+places / 4)"},
        {"name": "prominence", "weight": 0.15 if (is_headline or sentence_index < 3) else 0.0, "detail": "headline or one of the first 3 sentences"},
        {"name": "topic", "weight": 0.15 if claim_type in _HIGH_STAKES else 0.0, "detail": "health, political, policy, economic or scientific topic"},
    ]
    return {"score": round(min(1.0, sum(p["weight"] for p in parts)), 2), "components": parts}
