"""Small text helpers shared by clustering, copy detection and conflict detection."""
from __future__ import annotations

import re
from typing import List

STOPWORDS = frozenset(
    "the a an and or but of to in on for with at by from is are was were be been it this that these "
    "those as not no has have had will would can could should may might he she they we you i his her "
    "their our its says said".split()
)
_TOKEN = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_NUM = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?%?")


def tokenize(text: str, drop_stop: bool = True) -> List[str]:
    toks = _TOKEN.findall((text or "").lower())
    if drop_stop:
        toks = [t for t in toks if t not in STOPWORDS and len(t) > 1]
    return toks


def normalize(text: str) -> str:
    return " ".join(tokenize(text, drop_stop=False))


def extract_dates(text: str) -> List[str]:
    return _DATE.findall(text or "")


def extract_numbers(text: str) -> List[float]:
    out = []
    for m in _NUM.findall(_DATE.sub(" ", text or "")):
        try:
            out.append(float(m.replace(",", "").rstrip("%")))
        except ValueError:
            pass
    return out
