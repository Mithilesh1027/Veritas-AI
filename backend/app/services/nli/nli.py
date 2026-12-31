"""Natural-language-inference backends.

Convention: *premise* = an evidence sentence, *hypothesis* = the claim.
``predict`` returns an (n, 3) array of probabilities with columns

    0 = entailment (evidence supports the claim)
    1 = contradiction (evidence refutes the claim)
    2 = neutral

Rows sum to 1.

* ``HFNLIBackend``      - a trained NLI classifier (e.g. DeBERTa/RoBERTa fine-tuned on
  MNLI/SNLI/ANLI).  Probabilities = softmax(logits / T).  T=1 is the raw model output;
  fit T on labelled data with ``calibration.fit_temperature`` to calibrate.  Column order
  is read from the model's ``id2label`` - never hard-coded.
* ``LexicalNLIBackend`` - transparent, formula-only baseline for offline use.  NOT a
  trained model and NOT calibrated; the report says so.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
import re
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

import numpy as np

from .text_utils import content_tokens, is_number, negation_count

LABEL_ORDER = ("entailment", "contradiction", "neutral")


class NLIBackend(ABC):
    name: str = "abstract"
    model_based: bool = False
    calibrated: bool = False

    @abstractmethod
    def predict(self, premises: Sequence[str], hypothesis: str) -> np.ndarray:
        """(n, 3) probabilities in ``LABEL_ORDER``."""

    def describe(self) -> Dict[str, Any]:
        return {"name": self.name, "model_based": self.model_based, "calibrated": self.calibrated}


def softmax(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    z = np.asarray(logits, dtype=float) / float(temperature)
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


class HFNLIBackend(NLIBackend):
    """Wraps any callable ``logits_fn(premises, hypothesis) -> (n, num_labels) logits``.

    Use ``HFNLIBackend.from_pretrained`` to build one from a Hugging Face checkpoint.
    """
    model_based = True

    def __init__(self, logits_fn: Callable[[Sequence[str], str], np.ndarray],
                 id2label: Mapping[int, str], model_name: str = "custom",
                 temperature: float = 1.0, calibrated: bool = False) -> None:
        if temperature <= 0:
            raise ValueError("temperature must be > 0")
        self._logits_fn = logits_fn
        self.model_name = model_name
        self.temperature = float(temperature)
        self.calibrated = bool(calibrated)
        self.name = f"hf-nli:{model_name}"
        self._column_for: List[int] = self._map_labels(id2label)

    @staticmethod
    def _map_labels(id2label: Mapping[int, str]) -> List[int]:
        found: Dict[str, int] = {}
        for idx, label in id2label.items():
            low = str(label).lower()
            key = ("entailment" if "entail" in low else
                   "contradiction" if "contradict" in low else
                   "neutral" if "neutral" in low else None)
            if key is None:
                raise ValueError(
                    f"Cannot interpret NLI label {label!r} (index {idx}); the checkpoint's id2label "
                    f"must name entailment/contradiction/neutral.")
            if key in found:
                raise ValueError(f"NLI label {key!r} appears twice in id2label")
            found[key] = int(idx)
        missing = [k for k in LABEL_ORDER if k not in found]
        if missing:
            raise ValueError(f"id2label is missing {missing}")
        return [found[k] for k in LABEL_ORDER]

    def predict(self, premises: Sequence[str], hypothesis: str) -> np.ndarray:
        if len(premises) == 0:
            return np.zeros((0, 3))
        logits = np.asarray(self._logits_fn(list(premises), hypothesis), dtype=float)
        return softmax(logits[:, self._column_for], self.temperature)

    def describe(self) -> Dict[str, Any]:
        d = super().describe()
        d.update({"model": self.model_name, "temperature": self.temperature,
                  "probability": "softmax(logits / temperature)"})
        return d

    @classmethod
    def from_pretrained(cls, model_name: str = "cross-encoder/nli-deberta-v3-base",
                        temperature: float = 1.0, calibrated: bool = False,
                        device: Optional[str] = None, batch_size: int = 16,
                        max_length: int = 512) -> "HFNLIBackend":
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as exc:  # pragma: no cover
            raise ImportError("pip install torch transformers to use HFNLIBackend") from exc
        tok = AutoTokenizer.from_pretrained(model_name)
        model = AutoModelForSequenceClassification.from_pretrained(model_name)
        model.eval()
        if device:
            model.to(device)

        def logits_fn(premises: Sequence[str], hypothesis: str) -> np.ndarray:  # pragma: no cover
            chunks = []
            for i in range(0, len(premises), batch_size):
                batch = list(premises[i:i + batch_size])
                enc = tok(batch, [hypothesis] * len(batch), truncation=True, max_length=max_length,
                          padding=True, return_tensors="pt")
                if device:
                    enc = {k: v.to(device) for k, v in enc.items()}
                with torch.no_grad():
                    chunks.append(model(**enc).logits.detach().cpu().numpy())
            return np.concatenate(chunks, axis=0)

        return cls(logits_fn, model.config.id2label, model_name, temperature, calibrated)


class LexicalNLIBackend(NLIBackend):
    """Conservative formula-only baseline; no learned parameters or randomness.

    For premise P and hypothesis H, tokenize and stem content words, excluding stopwords
    and negators. Apply these rules in order:

    1. Explicit non-assertive wording (e.g. “did not state/confirm”, “no evidence that”,
       “unclear whether”) maps to (p_entail, p_contradict, p_neutral) = (0, 0, 1).
    2. Require H's complete stemmed content-token sequence to appear contiguously in P.
       If it does not, map to (0, 0, 1); topic overlap alone is not entailment.
    3. Compute numeric_mismatch when both texts contain numbers but share none, and
       polarity_mismatch when the parity of their negation counts differs. Let m=1 if
       either mismatch holds, else m=0.
    4. coverage = |H_tokens ∩ P_tokens| / |H_tokens|, dropping H numbers only when
       numeric_mismatch holds. Then p_entail=coverage*(1-m), p_contradict=coverage*m,
       and p_neutral=1-coverage.

    This intentionally rejects paraphrases. These values are heuristic outputs, not
    calibrated NLI probabilities; use HFNLIBackend for model-based verification.
    """
    name = "lexical-formula"
    model_based = False
    calibrated = False

    def predict(self, premises: Sequence[str], hypothesis: str) -> np.ndarray:
        h_sequence = content_tokens(hypothesis)
        h_tokens = set(h_sequence)
        h_nums = {t for t in h_tokens if is_number(t)}
        h_neg = negation_count(hypothesis) % 2
        out = np.zeros((len(premises), 3), dtype=float)
        for i, prem in enumerate(premises):
            # Statements that explicitly say a source did not assess/establish the claim
            # are neutral; grammatical negation here is not a refutation of the claim.
            non_assertive = re.search(
                r"\b(?:did|does|do|has|have|was|were) not (?:state|say|mention|confirm\w*|establish\w*|report\w*|verify\w*|prove\w*)\b|"
                r"\bno evidence (?:that|for)\b|\bunclear whether\b", prem, re.I)
            if non_assertive:
                out[i] = (0.0, 0.0, 1.0)
                continue
            p_sequence = content_tokens(prem)
            p_tokens = set(p_sequence)
            p_nums = {t for t in p_tokens if is_number(t)}
            numeric_mismatch = bool(h_nums) and bool(p_nums) and not (h_nums & p_nums)
            polarity_mismatch = (negation_count(prem) % 2) != h_neg
            m = 1.0 if (numeric_mismatch or polarity_mismatch) else 0.0
            basis_sequence = [t for t in h_sequence if not (numeric_mismatch and is_number(t))]
            basis = set(basis_sequence)
            coverage = (len(basis & p_tokens) / len(basis)) if basis else 0.0
            # Require the hypothesis's content words in order; overlap by topic alone
            # (e.g. an Earth satellite orbiting Earth) must remain NEUTRAL.
            in_order = any(p_sequence[i:i + len(basis_sequence)] == basis_sequence
                           for i in range(max(0, len(p_sequence) - len(basis_sequence) + 1)))
            if not basis_sequence or not in_order:
                out[i] = (0.0, 0.0, 1.0)
                continue
            out[i] = (coverage * (1.0 - m), coverage * m, 1.0 - coverage)
        return out

    def describe(self) -> Dict[str, Any]:
        d = super().describe()
        d["formula"] = ("first require H's stemmed content-token sequence to occur in order in P, else "
                        "(p_entail,p_contradict,p_neutral)=(0,0,1); then coverage=|H∩P|/|H|; "
                        "m=1 for numeric or polarity mismatch; p_entail=coverage(1-m), "
                        "p_contradict=coverage*m, p_neutral=1-coverage")
        d["ordered_content_sequence_required"] = True
        d["non_assertive_rule"] = "reports not stating/confirming a claim, absence of evidence, and uncertainty phrases map to neutral"
        d["kind"] = "heuristic baseline, not a trained model"
        return d
