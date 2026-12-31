"""Deterministic text helpers: sentence splitting (with offsets), tokenisation,
crude stemming, shingles, URL/domain normalisation.  No models, no randomness."""
from __future__ import annotations

import re
from typing import FrozenSet, List, Optional, Set, Tuple
from urllib.parse import urlparse

STOPWORDS: FrozenSet[str] = frozenset(
    "a an the of to in on at by for from with as is are was were be been being it its this that "
    "these those and or but if then than so such into over under about after before during while "
    "who whom which what when where why how has have had do does did will would shall should can "
    "could may might must i you he she we they them his her their our your".split()
)

# Raw (unstemmed) tokens that flip polarity.  Used by the lexical NLI baseline only.
NEGATORS: FrozenSet[str] = frozenset({
    "not", "no", "never", "none", "neither", "nor", "cannot", "false", "fake", "hoax",
    "denied", "denies", "deny", "denying", "refuted", "debunked", "misleading", "fabricated",
    "untrue", "incorrect", "bogus",
})

_ABBREV = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc", "e.g", "i.e", "no", "rs",
    "inc", "ltd", "co", "u.s", "u.k", "approx", "fig", "dept", "govt", "lt", "col", "gen", "sec",
    "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
}
_BOUNDARY = re.compile(r'([.!?]+["”’)\]]*)(\s+)|(\n+)')


def _add_span(spans: List[Tuple[str, int, int]], text: str, s: int, e: int) -> None:
    seg = text[s:e]
    if not seg.strip():
        return
    left = len(seg) - len(seg.lstrip())
    right = len(seg.rstrip())
    spans.append((text[s + left: s + right], s + left, s + right))


def split_sentences(text: str) -> List[Tuple[str, int, int]]:
    """Split into (sentence, start, end) with ``text[start:end] == sentence``."""
    spans: List[Tuple[str, int, int]] = []
    start = 0
    for m in _BOUNDARY.finditer(text):
        if m.group(3) is not None:                       # newline boundary
            _add_span(spans, text, start, m.start())
            start = m.end()
            continue
        punct = m.group(1)
        nxt = text[m.end(): m.end() + 1]
        if nxt and nxt.islower():                        # sentence cannot continue in lowercase
            continue
        if punct == ".":
            m_word = re.search(r"([A-Za-z.]+)$", text[start:m.start(1)])
            word = m_word.group(1).lower().rstrip(".") if m_word else ""
            if word in _ABBREV or (len(word) == 1 and word.isalpha()):
                continue
        _add_span(spans, text, start, m.end(1))
        start = m.end()
    _add_span(spans, text, start, len(text))
    return spans


# ---- tokenisation ---------------------------------------------------------------------
_CONTRACTION = re.compile(r"(?i)\b(\w+?)n['’]t\b")
_TOKEN = re.compile(r"\d+(?:[,.]\d+)*|[^\W_]+", re.UNICODE)
_NUM = re.compile(r"^\d+(?:\.\d+)?$")


def tokenize(text: str) -> List[str]:
    """Lower-cased tokens; contractions expanded ("didn't" -> "did not"); numbers
    normalised ("40,000" -> "40000")."""
    text = _CONTRACTION.sub(lambda m: m.group(1) + " not", text)
    out = []
    for tok in _TOKEN.findall(text):
        tok = tok.lower()
        if tok[0].isdigit():
            tok = tok.replace(",", "")
        out.append(tok)
    return out


def is_number(tok: str) -> bool:
    return bool(_NUM.match(tok))


def stem(tok: str) -> str:
    """Deliberately crude suffix stripper (documented, deterministic)."""
    if any(c.isdigit() for c in tok):
        return tok
    if tok.endswith("ies") and len(tok) > 4:
        tok = tok[:-3] + "y"
    elif tok.endswith("ing") and len(tok) > 5:
        tok = tok[:-3]
    elif tok.endswith("ed") and len(tok) > 4:
        tok = tok[:-2]
    elif tok.endswith("es") and len(tok) > 4:
        tok = tok[:-2]
    elif tok.endswith("s") and not tok.endswith("ss") and len(tok) > 3:
        tok = tok[:-1]
    if tok.endswith("e") and len(tok) > 3:
        tok = tok[:-1]
    return tok


def content_tokens(text: str) -> List[str]:
    """Stemmed tokens with stopwords and negators removed (numbers kept)."""
    return [stem(t) for t in tokenize(text) if t not in STOPWORDS and t not in NEGATORS]


def negation_count(text: str) -> int:
    return sum(1 for t in tokenize(text) if t in NEGATORS)


def shingles(text: str, n: int) -> Set[Tuple[str, ...]]:
    toks = tokenize(text)
    if not toks:
        return set()
    if len(toks) < n:
        return {tuple(toks)}
    return {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def containment(a: Set, b: Set) -> float:
    """|A ∩ B| / min(|A|, |B|)  (0 if either set is empty)."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


# ---- urls -----------------------------------------------------------------------------
_SECOND_LEVEL = {"co", "com", "org", "gov", "ac", "edu", "net", "nic"}

# Platforms where each subdomain is a different publisher: the full host is the publisher key.
MULTI_TENANT_HOSTS = frozenset({
    "blogspot.com", "wordpress.com", "medium.com", "substack.com", "github.io", "netlify.app",
    "vercel.app", "pages.dev", "wixsite.com", "weebly.com", "tumblr.com", "livejournal.com",
    "herokuapp.com", "web.app", "firebaseapp.com", "ghost.io", "blogspot.in",
})


def registered_domain(url: Optional[str]) -> Optional[str]:
    """Heuristic publisher key (no public-suffix list): ``news.bbc.co.uk`` -> ``bbc.co.uk``;
    on multi-tenant platforms the full host is kept (``alice.medium.com`` stays distinct from
    ``bob.medium.com``)."""
    if not url:
        return None
    host = urlparse(url if "//" in url else "//" + url).netloc.lower().split("@")[-1].split(":")[0]
    if not host:
        return None
    labels = [l for l in host.split(".") if l]
    if labels and labels[0] == "www":
        labels = labels[1:]
    if len(labels) <= 2:
        return ".".join(labels) or None
    if len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL:
        base = ".".join(labels[-3:])
    else:
        base = ".".join(labels[-2:])
    if base in MULTI_TENANT_HOSTS:
        return ".".join(labels)
    return base


def normalize_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    p = urlparse(url if "//" in url else "//" + url)
    return (p.netloc.lower().removeprefix("www.") + p.path.rstrip("/")).lower() or None
