"""Fit the few parameters that cannot be derived from first principles, on labelled data.

* ``fit_temperature``          - NLI temperature T minimising negative log-likelihood of
                                 softmax(logits / T) on labelled NLI examples.
* ``choose_threshold_max_f1``  - threshold on a similarity score (relevance, near-duplicate
                                 containment, fact-check match) maximising F1.
* ``expected_calibration_error`` / ``stance_metrics`` - how good the result is.

Each ``fit_*`` / ``choose_*`` returns an entry ``{"value", "method", "n", ...metrics}`` that
``Config.with_calibration`` records as provenance.  Test-set data must be disjoint from
the data used to fit.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Mapping, Sequence

import numpy as np
from scipy.optimize import minimize_scalar

from .nli import LABEL_ORDER, softmax


def expected_calibration_error(probs: np.ndarray, labels: np.ndarray, n_bins: int = 10) -> float:
    """ECE = sum_b (|b|/n) * | accuracy(b) - mean confidence(b) |  (equal-width bins on top-1 confidence)."""
    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int)
    conf = probs.max(axis=1)
    correct = (probs.argmax(axis=1) == labels).astype(float)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (conf > lo) & (conf <= hi) if lo > 0 else (conf >= lo) & (conf <= hi)
        if mask.any():
            ece += mask.mean() * abs(correct[mask].mean() - conf[mask].mean())
    return float(ece)


def _nll(logits: np.ndarray, labels: np.ndarray, T: float) -> float:
    p = softmax(logits, T)
    return float(-np.mean(np.log(np.clip(p[np.arange(len(labels)), labels], 1e-12, 1.0))))


def fit_temperature(logits: np.ndarray, labels: Sequence[int]) -> Dict[str, Any]:
    """``logits`` columns and ``labels`` must follow ``nli.LABEL_ORDER``
    (0 = entailment, 1 = contradiction, 2 = neutral)."""
    logits = np.asarray(logits, dtype=float)
    labels = np.asarray(labels, dtype=int)
    if logits.ndim != 2 or logits.shape[1] != 3 or len(labels) != len(logits):
        raise ValueError("logits must be (n, 3) in LABEL_ORDER and labels length n")
    res = minimize_scalar(lambda lt: _nll(logits, labels, float(np.exp(lt))),
                          bounds=(np.log(0.05), np.log(20.0)), method="bounded",
                          options={"xatol": 1e-6})
    T = float(np.exp(res.x))
    return {"value": T, "method": "temperature scaling (NLL minimisation)", "n": int(len(labels)),
            "label_order": list(LABEL_ORDER),
            "nll_before": _nll(logits, labels, 1.0), "nll_after": _nll(logits, labels, T),
            "ece_before": expected_calibration_error(softmax(logits, 1.0), labels),
            "ece_after": expected_calibration_error(softmax(logits, T), labels)}


def choose_threshold_max_f1(scores: Sequence[float], labels: Sequence[int]) -> Dict[str, Any]:
    """Pick t maximising F1 of the rule ``score >= t`` (candidates = midpoints between distinct
    scores; ties resolve to the highest t, i.e. the higher-precision choice)."""
    s = np.asarray(scores, dtype=float)
    y = np.asarray(labels, dtype=int)
    if len(s) != len(y) or len(s) == 0:
        raise ValueError("scores and labels must be non-empty and equal length")
    if y.sum() == 0 or y.sum() == len(y):
        raise ValueError("need both positive and negative examples to choose a threshold")
    uniq = np.unique(s)
    cands = np.concatenate([[uniq[0] - 1e-9], (uniq[:-1] + uniq[1:]) / 2.0, [uniq[-1] + 1e-9]])
    best = None
    for t in cands:
        pred = s >= t
        tp = int((pred & (y == 1)).sum())
        fp = int((pred & (y == 0)).sum())
        fn = int((~pred & (y == 1)).sum())
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        if best is None or f1 >= best["f1"]:
            best = {"value": float(t), "f1": f1, "precision": prec, "recall": rec}
    best.update({"method": "max-F1 threshold", "n": int(len(y)), "n_positive": int(y.sum())})
    return best


def stance_metrics(y_true: Sequence[str], y_pred: Sequence[str],
                   classes: Sequence[str] = ("SUPPORTS", "REFUTES", "NEUTRAL", "IRRELEVANT")) -> Dict[str, Any]:
    yt, yp = list(y_true), list(y_pred)
    if len(yt) != len(yp) or not yt:
        raise ValueError("y_true and y_pred must be non-empty and equal length")
    conf = {a: {b: 0 for b in classes} for a in classes}
    for a, b in zip(yt, yp):
        conf[a][b] += 1
    per = {}
    for c in classes:
        tp = conf[c][c]
        fp = sum(conf[o][c] for o in classes if o != c)
        fn = sum(conf[c][o] for o in classes if o != c)
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        per[c] = {"precision": p, "recall": r, "f1": (2 * p * r / (p + r)) if p + r else 0.0,
                  "support": sum(conf[c].values())}
    return {"accuracy": sum(conf[c][c] for c in classes) / len(yt),
            "macro_f1": float(np.mean([per[c]["f1"] for c in classes])),
            "per_class": per, "confusion": conf, "n": len(yt)}


def update_calibration_file(path: str, entries: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    current: Dict[str, Any] = {}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            current = json.load(fh)
    current.update({k: dict(v) for k, v in entries.items()})
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(current, fh, indent=2)
    return current
