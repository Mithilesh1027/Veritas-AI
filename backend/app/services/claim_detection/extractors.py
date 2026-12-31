"""Rule-based extraction of dates, numbers/amounts, locations and named entities.

These are transparent heuristics (regex + gazetteer), not a trained NER model. They miss things and can
mislabel; the ``EntityExtractor`` seam lets a spaCy model replace them later without touching callers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .gazetteer import LOCATION_KIND, LOCATION_RE

Span = tuple[int, int]

_MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_DAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
_MONTH_WORDS = {"january", "february", "march", "april", "may", "june", "july", "august", "september",
                "october", "november", "december", "sept"} | set(_MONTHS)


def _mnum(name: str) -> int:
    return _MONTHS.index(name[:3].lower()) + 1


def _overlaps(s: int, e: int, used: list[Span]) -> bool:
    return any(s < ue and us < e for us, ue in used)


# ------------------------------------------------------------------ dates
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DMY = re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<m>{_MONTH})\.?,?\s+(?P<y>\d{{4}})\b")
_MDY = re.compile(rf"\b(?P<m>{_MONTH})\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y>\d{{4}})\b")
_MY = re.compile(rf"\b(?P<m>{_MONTH})\.?,?\s+(?P<y>(?:19|20)\d{{2}})\b")
_FISCAL = re.compile(r"\b(?:FY\s?)?(?P<y>20\d{2})\s?[-–/]\s?(?P<y2>\d{2})\b")
_DM1 = re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<m>{_MONTH})\b")
_DM2 = re.compile(rf"\b(?P<m>{_MONTH})\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*,?\s*\d)")
_YEAR_CTX = re.compile(
    r"\b(?i:in|by|since|until|till|from|during|before|after|through|throughout|of|for|to|FY|fiscal(?:\s+year)?|year|"
    r"early|late|mid|end\s+of|start\s+of)\s+(?:the\s+(?:year|end|start)\s+(?:of\s+)?)?(?P<y>(?:19|20)\d{2})\b(?![\d,.]\d|%)"
)
_RELATIVE = re.compile(r"\b(?i:today|yesterday|tomorrow|tonight|(?:last|next|this|coming)\s+(?:week|month|year|weekend|quarter))\b")


def extract_dates(text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    used: list[Span] = []

    def add(kind: str, raw: str, iso: str | None, s: int, e: int) -> None:
        if not _overlaps(s, e, used):
            used.append((s, e))
            out.append({"raw": raw, "kind": kind, "iso": iso, "start": s, "end": e})

    for m in _ISO.finditer(text):
        y, mo, d = (int(g) for g in m.groups())
        if 1 <= mo <= 12 and 1 <= d <= 31:
            add("FULL", m.group(), f"{y:04d}-{mo:02d}-{d:02d}", *m.span())
    for rx in (_DMY, _MDY):
        for m in rx.finditer(text):
            d = int(m.group("d"))
            if 1 <= d <= 31:
                add("FULL", m.group(), f"{int(m.group('y')):04d}-{_mnum(m.group('m')):02d}-{d:02d}", *m.span())
    for m in _MY.finditer(text):
        add("MONTH_YEAR", m.group(), f"{int(m.group('y')):04d}-{_mnum(m.group('m')):02d}", *m.span())
    for m in _FISCAL.finditer(text):
        y, y2 = int(m.group("y")), int(m.group("y2"))
        if y2 == (y + 1) % 100:
            add("FISCAL_YEAR", m.group(), f"{y}-{y2:02d}", *m.span())
    for rx in (_DM1, _DM2):
        for m in rx.finditer(text):
            if 1 <= int(m.group("d")) <= 31:
                add("DAY_MONTH", m.group(), None, *m.span())
    for m in _YEAR_CTX.finditer(text):
        add("YEAR", m.group("y"), m.group("y"), *m.span("y"))
    for m in _RELATIVE.finditer(text):
        add("RELATIVE", m.group(), None, *m.span())
    return sorted(out, key=lambda d: d["start"])


# ------------------------------------------------------------------ numbers
_NUM = r"(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?"
_UNIT = r"(?:lakh\s+crore|lac\s+crore|crore|lakh|lac|trillion|billion|million|thousand|bn|mn)"
_MULT = {"lakh crore": 10**12, "lac crore": 10**12, "crore": 10**7, "lakh": 10**5, "lac": 10**5,
         "trillion": 10**12, "billion": 10**9, "bn": 10**9, "million": 10**6, "mn": 10**6, "thousand": 10**3}
_CUR = {"₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "rupees": "INR", "$": "USD", "us$": "USD",
        "usd": "USD", "dollars": "USD", "€": "EUR", "euros": "EUR", "£": "GBP", "pounds": "GBP"}

_AMT_PRE = re.compile(rf"(?<![A-Za-z])(?P<cur>₹|Rs\.?|INR|US\$|USD|\$|€|£)\s?(?P<num>{_NUM})(?:\s?(?P<unit>{_UNIT})\b)?")
_AMT_POST = re.compile(rf"(?<![\w.,₹$€£])(?P<num>{_NUM})(?:\s?(?P<unit>{_UNIT}))?\s+(?P<cur>rupees|dollars|euros|pounds)\b")
_PCT = re.compile(rf"(?<![\w.,])(?P<num>{_NUM})\s?(?:%|per\s?cent\b|percent\b)")
_QTY = re.compile(rf"(?<![\w.,\-₹$€£])(?P<num>{_NUM})(?:\s?(?P<unit>{_UNIT})\b)?(?!\w)")
_NOUN_STOP = {
    "in", "on", "at", "by", "for", "from", "to", "of", "and", "or", "with", "per", "as", "is", "are", "was", "were",
    "will", "would", "has", "have", "had", "that", "which", "who", "the", "a", "an", "this", "these", "those",
    "after", "before", "during", "since", "until", "within", "across", "under", "over", "between", "than", "but",
    "if", "when", "while", "be", "been", "said", "says",
}


def _value(num: str, unit: str | None) -> str:
    d = Decimal(num.replace(",", ""))
    if unit:
        d *= _MULT[re.sub(r"\s+", " ", unit.lower())]
    d = d.normalize()
    return str(int(d)) if d == d.to_integral_value() else format(d, "f")


def extract_numbers(text: str, dates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    used: list[Span] = [(d["start"], d["end"]) for d in dates]
    out: list[dict[str, Any]] = []

    def add(item: dict[str, Any]) -> None:
        s, e = item["start"], item["end"]
        if not _overlaps(s, e, used):
            used.append((s, e))
            out.append(item)

    for rx in (_AMT_PRE, _AMT_POST):
        for m in rx.finditer(text):
            cur = _CUR[m.group("cur").lower()]
            add({"raw": m.group(), "value": _value(m.group("num"), m.group("unit")), "kind": "AMOUNT",
                 "unit": None, "currency": cur, "start": m.start(), "end": m.end()})
    for m in _PCT.finditer(text):
        add({"raw": m.group(), "value": _value(m.group("num"), None), "kind": "PERCENT", "unit": "percent",
             "currency": None, "start": m.start(), "end": m.end()})
    for m in _QTY.finditer(text):
        noun = re.match(r"\s+([a-z][a-z-]*)", text[m.end():])
        unit = noun.group(1) if noun and noun.group(1) not in _NOUN_STOP else None
        add({"raw": m.group(), "value": _value(m.group("num"), m.group("unit")), "kind": "QUANTITY",
             "unit": unit, "currency": None, "start": m.start(), "end": m.end()})
    return sorted(out, key=lambda n: n["start"])


# ------------------------------------------------------------------ locations
def extract_locations(text: str) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out = []
    for m in LOCATION_RE.finditer(text):
        if m.group() not in seen:
            seen.add(m.group())
            out.append({"text": m.group(), "kind": LOCATION_KIND[m.group()], "start": m.start(), "end": m.end()})
    return out


# ------------------------------------------------------------------ entities
_TITLES = {"minister", "president", "secretary", "governor", "justice", "commissioner", "chairman", "chairperson",
           "ceo", "director", "mr", "mrs", "ms", "dr", "prof", "shri", "smt", "sir", "general", "judge", "senator"}
_ORG_KW = {"ministry", "department", "commission", "corporation", "board", "bank", "limited", "ltd", "inc",
           "university", "authority", "council", "railways", "agency", "party", "committee", "court", "parliament",
           "assembly", "institute", "association", "organisation", "organization", "company", "police", "army",
           "navy", "forum", "government", "secretariat", "tribunal", "bureau", "services", "group", "foundation",
           "trust", "society", "league", "union"}
_LEADING_STOP = {"the", "a", "an", "in", "on", "at", "by", "for", "with", "after", "before", "according", "meanwhile",
                 "however", "this", "that", "these", "those", "it", "he", "she", "they", "we", "i", "our", "their",
                 "his", "her", "and", "but", "if", "as", "while", "when", "during", "since", "from", "to", "of",
                 "officials", "reports", "sources"}
_CONNECTORS = {"of", "for", "de", "&"}
_NOT_CAP = _MONTH_WORDS | _DAYS


def _clean(tok: str) -> str:
    return tok.strip("()[]{}\"'“”‘’,;:!?")


def extract_entities(text: str, locations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    loc_names = {l["text"] for l in locations}
    toks = [(m.group(), m.start(), m.end()) for m in re.finditer(r"\S+", text)]

    def core(i: int) -> str:
        c = _clean(toks[i][0])
        return c if c.lower().rstrip(".") in _TITLES else c.rstrip(".")

    def is_cap(i: int) -> bool:
        c = core(i)
        return bool(c) and c[0].isupper() and c.lower() not in _NOT_CAP

    def ends_phrase(i: int) -> bool:
        t = _clean(toks[i][0]) if toks[i][0][-1] in "\"'”’)" else toks[i][0]
        return t[-1:] in ",;:!?." and core(i).lower().rstrip(".") not in _TITLES and t[-1:] != "" and not (
            t.endswith(".") and t.rstrip(".").lower() in _TITLES)

    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    i = 0
    while i < len(toks):
        if not is_cap(i):
            i += 1
            continue
        j, words = i, []
        while j < len(toks):
            words.append(j)
            if ends_phrase(j):
                break
            nxt = j + 1
            if nxt < len(toks) and is_cap(nxt):
                j = nxt
            elif nxt + 1 < len(toks) and core(nxt).lower() in _CONNECTORS and is_cap(nxt + 1):
                words.append(nxt)
                j = nxt + 1
            else:
                break
        first_tok = words[0]
        while words and core(words[0]).lower() in _LEADING_STOP:
            words.pop(0)
        i = j + 1
        if not words:
            continue
        names = [core(w) for w in words]
        phrase = " ".join(names)
        at_start = words[0] == 0 or (first_tok == 0 and len(words) == 1)
        if phrase in loc_names:
            continue
        low = [n.lower().rstrip(".") for n in names]
        etype, title = None, None
        t_idx = max((k for k, n in enumerate(low) if n in _TITLES), default=None)
        if t_idx is not None:
            rest = names[t_idx + 1:]
            if not rest:
                continue  # a bare role such as "Prime Minister"
            etype, title, phrase = "PERSON", " ".join(names[: t_idx + 1]), " ".join(rest)
        elif len(names) == 1 and re.fullmatch(r"[A-Z]{2,8}", names[0]):
            etype = "ACRONYM"
        elif low[-1] in _ORG_KW or low[0] in _ORG_KW:
            etype = "ORG"
        elif len(names) == 1 and at_start:
            continue  # sentence-initial single capitalized word: too ambiguous
        else:
            etype = "PROPER_NOUN"
        key = (phrase.lower(), etype)
        if key in seen:
            continue
        seen.add(key)
        item: dict[str, Any] = {"text": phrase, "entity_type": etype,
                                "start": toks[words[0]][1],
                                "end": toks[words[-1]][2]}
        if title:
            item["title"] = title
        out.append(item)
    return out


@dataclass
class Attributes:
    entities: list[dict[str, Any]] = field(default_factory=list)
    numbers: list[dict[str, Any]] = field(default_factory=list)
    dates: list[dict[str, Any]] = field(default_factory=list)
    locations: list[dict[str, Any]] = field(default_factory=list)


def extract_attributes(text: str) -> Attributes:
    dates = extract_dates(text)
    locations = extract_locations(text)
    numbers = extract_numbers(text, dates)
    blocked = [(d["start"], d["end"]) for d in dates] + [(n["start"], n["end"]) for n in numbers]
    entities = [e for e in extract_entities(text, locations) if not _overlaps(e["start"], e["end"], blocked)]
    return Attributes(entities, numbers, dates, locations)
