"""Deterministic similarity and optional local NLI model adapters.

No model is downloaded. Model paths must refer to locally available files/directories.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = {"the", "and", "was", "were", "is", "are", "in", "on", "at", "by", "for", "from", "to", "of", "a", "an", "has", "have", "had", "did", "do", "does", "that", "this", "with"}


def _terms(text: str) -> list[str]:
    words = [w for w in _TOKEN.findall(text.lower()) if len(w) > 1 and w not in _STOP]
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


def _tfidf_cosine(left: str, right: str) -> float:
    """Pairwise TF-IDF cosine; IDF=ln((N+1)/(df+1))+1, N=2 documents."""
    docs = [
        {term: terms.count(term) for term in set(terms)}
        for terms in (_terms(left), _terms(right))
    ]
    vocabulary = set(docs[0]) | set(docs[1])
    if not vocabulary:
        return 0.0
    vectors: list[dict[str, float]] = []
    for doc in docs:
        vector = {}
        for term, tf in doc.items():
            df = sum(term in other for other in docs)
            idf = math.log(3 / (df + 1)) + 1
            vector[term] = tf * idf
        vectors.append(vector)
    dot = sum(vectors[0].get(t, 0.0) * vectors[1].get(t, 0.0) for t in vocabulary)
    norms = [math.sqrt(sum(value * value for value in v.values())) for v in vectors]
    return round(dot / (norms[0] * norms[1]), 6) if norms[0] and norms[1] else 0.0


@lru_cache(maxsize=4)
def _sentence_model(path: str):
    if not path or not Path(path).exists():
        return None
    try:
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(path, local_files_only=True)
    except Exception:
        return None


@lru_cache(maxsize=4)
def _nli_pipeline(path: str):
    if not path or not Path(path).exists():
        return None
    try:
        from transformers import pipeline
        return pipeline("text-classification", model=path, tokenizer=path, local_files_only=True)
    except Exception:
        return None


def similarity(claim: str, evidence_text: str, model_path: str = "") -> tuple[float, str]:
    """Return cosine similarity and its method; it is relevance, never truth confidence."""
    model = _sentence_model(model_path)
    if model is not None:
        try:
            vectors = model.encode([claim, evidence_text], normalize_embeddings=True)
            score = float(sum(float(a) * float(b) for a, b in zip(vectors[0], vectors[1])))
            return round(max(0.0, min(1.0, score)), 6), "LOCAL_SENTENCE_EMBEDDING_COSINE"
        except Exception:
            pass
    return _tfidf_cosine(claim, evidence_text), "PAIRWISE_TFIDF_COSINE"


def _label_name(raw: str, id2label: dict[Any, Any]) -> str:
    value = str(raw).strip().lower().replace("-", "_").replace(" ", "_")
    if value.startswith("label_"):
        try:
            value = str(id2label.get(int(value.split("_", 1)[1]), raw)).lower().replace("-", "_")
        except (ValueError, TypeError):
            pass
    return value


def model_nli(claim: str, premise: str, model_path: str = "") -> dict[str, Any] | None:
    """Run a local sequence-pair NLI classifier; return its raw model probabilities."""
    classifier = _nli_pipeline(model_path)
    if classifier is None:
        return None
    try:
        raw = classifier({"text": premise, "text_pair": claim}, top_k=None)
        if raw and isinstance(raw[0], list):
            raw = raw[0]
        id2label = getattr(classifier.model.config, "id2label", {}) or {}
        scores = {_label_name(item["label"], id2label): float(item["score"]) for item in raw}
        best = max(scores, key=scores.get)
    except Exception:
        return None
    if "entail" in best or "support" in best:
        label = "SUPPORTS"
    elif "contrad" in best or "refut" in best:
        label = "REFUTES"
    elif "neutral" in best:
        label = "NEUTRAL"
    else:
        return None
    return {"label": label, "scores": scores, "model": str(getattr(classifier.model.config, "_name_or_path", model_path))}