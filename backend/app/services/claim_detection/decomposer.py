"""Split one factual sentence into independently checkable claims (rule-based).

Derived wording is templated and marked via ``derivation`` so nothing is passed off as the article's own text.
We do NOT infer facts that are not stated (e.g. "the project starts in 2027" from "creates jobs in 2027").
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .extractors import Attributes, extract_attributes
from .lexicon import ADVERBS, AUX, DETERMINERS, FINITE_FORMS, MODALS, PREPOSITIONS, REPORTING


@dataclass
class ParsedClause:
    subject: str | None
    predicate: str
    verb: str
    obj: str
    tail: str


@dataclass
class ClaimDraft:
    text: str
    derivation: str  # SENTENCE | CLAUSE | CORE | FACET
    attribution: str | None = None
    unresolved_reference: bool = False


def _tokens(text: str) -> list[str]:
    return text.strip().rstrip(".!?").split()


def parse_clause(text: str, allow_verb_first: bool = False) -> ParsedClause | None:
    """Parse subject/verb/object. A clause-initial word is only a verb for fragments ("...that will create X")."""
    toks = _tokens(text)
    low = [t.lower().strip(",;") for t in toks]
    v = None
    for i, t in enumerate(low):
        if i == 0 and not allow_verb_first:
            continue
        prev_det = i > 0 and low[i - 1] in DETERMINERS
        if t in AUX:
            v = i
            break
        if t in FINITE_FORMS and not prev_det:
            v = i
            break
    if v is None:
        for i, t in enumerate(low):  # fallback: any -ed word not right after a determiner
            if i > 0 and t.endswith("ed") and len(t) > 4 and low[i - 1] not in DETERMINERS:
                v = i
                break
    if v is None:
        return None
    j = v
    pred = []
    while j < len(low) and (low[j] in AUX or low[j] in ADVERBS):
        pred.append(toks[j])
        j += 1
    if j < len(low):
        last_aux = next((low[k] for k in range(j - 1, v - 1, -1) if low[k] in AUX), None)
        nxt = low[j]
        if nxt in FINITE_FORMS or nxt.endswith(("ed", "ing")) or (last_aux in MODALS) or not pred:
            pred.append(toks[j])
            j += 1
            if nxt == "valued" and j < len(low) and low[j] == "at":
                pred.append(toks[j])
                j += 1
    if not pred:
        return None
    k = j
    while k < len(low) and low[k] not in PREPOSITIONS and not toks[k].endswith(","):
        k += 1
    if k < len(toks) and toks[k].endswith(","):
        k += 1
    obj = " ".join(toks[j:k]).strip(",")
    tail = " ".join(toks[k:])
    subject = " ".join(toks[:v]) or None
    verb = next((p for p in reversed(pred) if p.lower() not in AUX and p.lower() not in ADVERBS), pred[-1])
    return ParsedClause(subject, " ".join(pred), verb, obj, tail)


def head_noun(obj: str) -> str | None:
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z-]*", obj)]
    return words[-1].lower() if words else None


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


_JOIN = re.compile(r"\s*,?\s+\b(?P<w>and|but|while)\b\s+", re.I)
_REL = re.compile(r"\s*,?\s+\b(?P<w>that|which|who)\b\s+", re.I)


def _split_clauses(text: str) -> list[tuple[str, str]]:
    """Return [(clause_text, link)] where link is '' | 'coord' | 'rel'."""
    body = text.strip().rstrip(".!?")
    for rx, link in ((_REL, "rel"), (_JOIN, "coord")):
        for m in rx.finditer(body):
            left, right = body[: m.start()], body[m.end():]
            pl, pr = parse_clause(left), parse_clause(right, allow_verb_first=True)
            if not pl or not pr:
                continue
            if link == "rel" and pr.subject is not None:
                continue  # "said that the project will..." is a complement clause, not a relative clause
            return [(left, "")] + _relink(_split_clauses(right), link)
    return [(body, "")]


def _relink(rest: list[tuple[str, str]], link: str) -> list[tuple[str, str]]:
    rest = list(rest)
    rest[0] = (rest[0][0], link)
    return rest


_ATTR = re.compile(
    r"^(?P<attr>.+?\b(?:said|says|claimed|claims|stated|alleged|reportedly said|told\s+\w+)|.+?\b(?:announced|confirmed|denied|warned)"
    r"(?=\s+that\b))\s*,?\s+(?:that\s+)?(?P<rest>.+)$", re.I)


def strip_attribution(sentence: str) -> tuple[str, str | None]:
    m = _ATTR.match(sentence.strip().rstrip("."))
    if m:
        rest = parse_clause(m.group("rest"))
        if rest and rest.subject:
            return m.group("rest"), m.group("attr").strip()
    return sentence.strip().rstrip("."), None


def _date_suffix(text: str, attrs: Attributes) -> str:
    if not attrs.dates:
        return ""
    d = attrs.dates[0]
    before = text[: d["start"]].split()
    prep = before[-1].lower() if before and before[-1].lower() in PREPOSITIONS else "in"
    return f" {prep} {d['raw']}"


def decompose(sentence: str) -> list[ClaimDraft]:
    body, attribution = strip_attribution(sentence)
    clauses = _split_clauses(body)
    parsed = [parse_clause(c, allow_verb_first=bool(link)) for c, link in clauses]
    drafts: list[ClaimDraft] = []
    first = parsed[0]
    head = head_noun(first.obj) if first and first.obj else None
    attrs0 = extract_attributes(clauses[0][0])
    amount = next((n for n in attrs0.numbers if n["kind"] == "AMOUNT"), None)
    place = attrs0.locations[0] if attrs0.locations else None
    facets = bool(first and first.subject and head and ((amount and place) or (len(clauses) > 1 and (amount or place))))

    if facets and first:
        det = first.obj.split()[0] if first.obj.split() and first.obj.split()[0].lower() in {"a", "an", "the"} else ""
        core = f"{_cap(first.subject or '')} {first.predicate} {det + ' ' if det else ''}{head}{_date_suffix(clauses[0][0], attrs0)}."
        drafts.append(ClaimDraft(re.sub(r"\s+", " ", core), "CORE", attribution))
        if amount:
            drafts.append(ClaimDraft(f"The {head} is valued at {amount['raw']}.", "FACET", attribution))
        if place:
            drafts.append(ClaimDraft(f"The {head} is in {place['text']}.", "FACET", attribution))
    else:
        drafts.append(ClaimDraft(_cap(clauses[0][0]) + ".", "SENTENCE" if len(clauses) == 1 else "CLAUSE", attribution))

    for (text, link), p in list(zip(clauses, parsed))[1:]:
        unresolved = False
        if p and p.subject is None:
            prev = next((q for q in reversed(parsed[: clauses.index((text, link))]) if q), None)
            if link == "rel" and head:
                subj = f"The {head}"
            elif link == "coord" and prev and prev.subject:
                subj = prev.subject
            else:
                subj, unresolved = "It", True
            text = f"{subj} {text}"
        drafts.append(ClaimDraft(_cap(text) + ".", "CLAUSE", attribution, unresolved))
    return drafts
