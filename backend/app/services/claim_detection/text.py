"""Article ingestion (normalization) and sentence segmentation. Pure Python, deterministic."""
from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from dataclasses import dataclass

MAX_CHARS = 50_000

_TAG_RE = re.compile(r"</?[A-Za-z][^>]*>")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

ABBREV = {
    "dr", "mr", "mrs", "ms", "prof", "sr", "jr", "st", "vs", "etc", "inc", "ltd", "co", "no", "rs",
    "govt", "min", "dept", "approx", "fig", "gen", "col", "lt", "capt", "sh", "smt", "hon", "mt",
    "ft", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
}
_BOUNDARY = re.compile(r"[.!?]+['\"”’)\]]*(?=\s)")
_STRIP = "\"'“‘("


@dataclass(frozen=True)
class Sentence:
    index: int
    text: str
    start: int
    end: int
    is_headline: bool = False


def normalize_text(raw: str) -> str:
    """Unescape entities, drop HTML tags/control chars, NFKC-normalize, collapse whitespace."""
    t = html.unescape(raw)
    t = _TAG_RE.sub(" ", t)
    t = unicodedata.normalize("NFKC", t)
    t = _CTRL_RE.sub("", t.replace("\r\n", "\n").replace("\r", "\n"))
    t = re.sub(r"[ \t\f\v]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    t = re.sub(r"\n{2,}", "\n", t)
    return t.strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_boundary(line: str, m: re.Match[str]) -> bool:
    after = line[m.end():].lstrip()
    if after and after[0].islower():
        return False
    core = m.group().rstrip("'\"”’)]")
    if core == ".":  # a single period may belong to an abbreviation or initials
        w = re.search(r"(\S+)$", line[: m.start()])
        word = (w.group(1) if w else "").strip(_STRIP)
        if word.lower() in ABBREV:
            return False
        if re.fullmatch(r"(?:[A-Za-z]\.)*[A-Za-z]", word) and (len(word) == 1 or "." in word):
            return False
    return True


def segment_sentences(text: str, first_index: int = 0) -> list[Sentence]:
    """Split normalized text into sentences. Newlines are hard boundaries (headlines, list items)."""
    out: list[Sentence] = []
    idx = first_index
    for line_m in re.finditer(r"[^\n]+", text):
        line, base = line_m.group(), line_m.start()
        spans: list[tuple[int, int]] = []
        start = 0
        for m in _BOUNDARY.finditer(line):
            if _is_boundary(line, m):
                spans.append((start, m.end()))
                start = m.end()
        if start < len(line):
            spans.append((start, len(line)))
        for s, e in spans:
            seg = line[s:e]
            stripped = seg.strip()
            if not stripped:
                continue
            lead = len(seg) - len(seg.lstrip())
            out.append(Sentence(idx, stripped, base + s + lead, base + s + lead + len(stripped)))
            idx += 1
    return out
