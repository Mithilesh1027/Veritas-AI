"""Canonical claim representation. Fields that cannot be determined are None; ``parsed`` says whether a verb group was found."""
from __future__ import annotations

import re
from typing import Any

from .decomposer import parse_clause
from .extractors import Attributes

_DET = re.compile(r"^(?:the|a|an|this|that|these|those)\s+", re.I)


def _strip_det(s: str) -> str:
    return _DET.sub("", s.strip())


def canonicalize(text: str, attrs: Attributes) -> dict[str, Any]:
    amount = next((n for n in attrs.numbers if n["kind"] == "AMOUNT"), None)
    qty = next((n for n in attrs.numbers if n["kind"] == "QUANTITY"), None)
    pct = next((n for n in attrs.numbers if n["kind"] == "PERCENT"), None)
    date = attrs.dates[0] if attrs.dates else None
    canon: dict[str, Any] = {
        "parsed": False, "subject": None, "predicate": None, "object": None,
        "amount": amount["value"] if amount else None, "currency": amount["currency"] if amount else None,
        "quantity": {"value": qty["value"], "unit": qty["unit"]} if qty else None,
        "percent": pct["value"] if pct else None,
        "location": attrs.locations[0]["text"] if attrs.locations else None,
        "date": (date["iso"] or date["raw"]) if date else None,
    }
    p = parse_clause(text)
    if not p:
        return canon
    obj = p.obj
    for n in attrs.numbers:  # figures live in their own fields, not in the object phrase
        obj = obj.replace(n["raw"], "")
    obj = _strip_det(re.sub(r"\s+", " ", obj).strip(" ,"))
    canon.update(
        parsed=True,
        subject=_strip_det(p.subject).capitalize() if p.subject else None,
        predicate=p.predicate.lower(),
        object=obj or None,
    )
    return canon
