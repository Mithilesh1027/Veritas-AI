"""Claim <-> sentence semantic similarity backends.

Every backend returns **cosine similarity** between the claim and each candidate text.

* ``SentenceTransformerBackend`` - dense embeddings from a sentence-transformers model
  (production path).  Cosine of L2-normalised embeddings, range [-1, 1].
* ``LexicalTfidfBackend``        - offline baseline.  Cosine of sublinear-TF * smoothed-IDF
  vectors over stemmed content tokens, range [0, 1].  Not semantic: it cannot match
  paraphrases that share no vocabulary.  Reported as ``model_based = False``.

Relevance used downstream is ``r = clip(cosine, 0, 1)``.
"""
from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections import Counter
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np

from .text_utils import content_tokens


class SimilarityBackend(ABC):
    name: str = "abstract"
    model_based: bool = False
    default_relevance_threshold: float = 0.0
    default_match_threshold: float = 0.0

    def fit(self, texts: Sequence[str]) -> None:  # corpus statistics, if any
        return None

    @abstractmethod
    def similarity(self, query: str, candidates: Sequence[str]) -> np.ndarray:
        """Cosine similarity of ``query`` to each candidate, shape (n,)."""

    def describe(self) -> Dict[str, Any]:
        return {"name": self.name, "model_based": self.model_based,
                "metric": "cosine", "relevance = clip(cosine, 0, 1)": True}


class LexicalTfidfBackend(SimilarityBackend):
    """cos( tfidf(a), tfidf(b) ) with

        tf(t, d)  = 1 + ln(count of t in d)          (sublinear)
        idf(t)    = ln((1 + N) / (1 + df(t))) + 1    (smoothed; N, df from the fitted corpus)

    over stemmed, stopword-free tokens.  ``fit`` must see the claim and all candidate
    texts so idf reflects this case's corpus (done by the pipeline).
    """
    name = "lexical-tfidf"
    model_based = False
    default_relevance_threshold = 0.20
    default_match_threshold = 0.50

    def __init__(self) -> None:
        self._df: Counter = Counter()
        self._n = 0

    def fit(self, texts: Sequence[str]) -> None:
        self._df = Counter()
        self._n = 0
        for t in texts:
            self._n += 1
            self._df.update(set(content_tokens(t)))

    def _idf(self, tok: str) -> float:
        return math.log((1 + self._n) / (1 + self._df.get(tok, 0))) + 1.0

    def _vector(self, text: str) -> Dict[str, float]:
        counts = Counter(content_tokens(text))
        return {t: (1.0 + math.log(c)) * self._idf(t) for t, c in counts.items()}

    def similarity(self, query: str, candidates: Sequence[str]) -> np.ndarray:
        q = self._vector(query)
        qn = math.sqrt(sum(v * v for v in q.values()))
        out = np.zeros(len(candidates), dtype=float)
        if qn == 0.0:
            return out
        for i, cand in enumerate(candidates):
            c = self._vector(cand)
            cn = math.sqrt(sum(v * v for v in c.values()))
            if cn == 0.0:
                continue
            dot = sum(v * c.get(t, 0.0) for t, v in q.items())
            out[i] = dot / (qn * cn)
        return out

    def describe(self) -> Dict[str, Any]:
        d = super().describe()
        d["formula"] = ("cosine of sublinear-TF x smoothed-IDF vectors over stemmed content tokens; "
                        "tf=1+ln(count), idf=ln((1+N)/(1+df))+1")
        d["calibrated"] = False
        return d


class SentenceTransformerBackend(SimilarityBackend):
    """Dense-embedding cosine similarity (requires ``sentence-transformers``).

    ``encode_fn`` may be injected (list[str] -> ndarray) for tests or custom encoders;
    rows are L2-normalised here so the dot product *is* the cosine.
    """
    model_based = True

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
                 encode_fn: Optional[Callable[[List[str]], np.ndarray]] = None,
                 default_relevance_threshold: float = 0.35,
                 default_match_threshold: float = 0.70) -> None:
        self.model_name = model_name
        self.name = f"sentence-transformers:{model_name}"
        self.default_relevance_threshold = default_relevance_threshold
        self.default_match_threshold = default_match_threshold
        if encode_fn is None:
            try:
                from sentence_transformers import SentenceTransformer  # lazy import
            except ImportError as exc:  # pragma: no cover
                raise ImportError("pip install sentence-transformers to use this backend") from exc
            model = SentenceTransformer(model_name)
            encode_fn = lambda texts: np.asarray(model.encode(list(texts), convert_to_numpy=True))
        self._encode = encode_fn

    @staticmethod
    def _normalise(m: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(m, axis=1, keepdims=True)
        norms[norms == 0.0] = 1.0
        return m / norms

    def similarity(self, query: str, candidates: Sequence[str]) -> np.ndarray:
        if len(candidates) == 0:
            return np.zeros(0)
        embs = self._normalise(np.asarray(self._encode([query] + list(candidates)), dtype=float))
        return embs[1:] @ embs[0]

    def describe(self) -> Dict[str, Any]:
        d = super().describe()
        d["model"] = self.model_name
        d["calibrated"] = False  # cosine scale is model-specific; thresholds come from Config
        return d
