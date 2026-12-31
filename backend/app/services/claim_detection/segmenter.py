"""Rule-based sentence segmentation (no external model). Offsets refer to the original text."""
import re
from dataclasses import dataclass

_ABBR = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc", "inc", "ltd", "co", "govt", "rs",
    "no", "nos", "fig", "approx", "dept", "min", "gen", "col", "hon", "u.s", "u.k", "e.g", "i.e", "lt", "capt",
}
_BOUNDARY = re.compile(r"[.!?।]+[\"'”’)\]]*(?=\s)")


@dataclass(frozen=True)
class Sentence:
    index: int
    text: str
    start: int
    end: int


def _is_boundary(paragraph: str, m: re.Match[str]) -> bool:
    punct = m.group(0)
    before = paragraph[: m.start()]
    last_word = re.findall(r"[\w.]+$", before)
    if "." in punct and last_word:
        w = last_word[0].lower().rstrip(".")
        if w in _ABBR or (len(w) == 1 and w.isalpha()) or re.fullmatch(r"(?:[a-z]\.)+[a-z]", w):
            return False
    nxt = paragraph[m.end():].lstrip()
    if nxt and nxt[0].islower() and not re.search(r"[!?।]", punct):
        return False
    return True


def split_sentences(text: str) -> list[Sentence]:
    sentences: list[Sentence] = []
    for para in re.finditer(r"[^\n]+", text):
        p, base = para.group(0), para.start()
        cut = 0
        pieces: list[tuple[int, int]] = []
        for m in _BOUNDARY.finditer(p):
            if _is_boundary(p, m):
                pieces.append((cut, m.end()))
                cut = m.end()
        pieces.append((cut, len(p)))
        for a, b in pieces:
            raw = p[a:b]
            stripped = raw.strip()
            if not stripped:
                continue
            lead = len(raw) - len(raw.lstrip())
            s = base + a + lead
            sentences.append(Sentence(len(sentences), stripped, s, s + len(stripped)))
    return sentences
