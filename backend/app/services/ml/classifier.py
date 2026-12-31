"""Optional local text-classification inference; no model is downloaded implicitly."""
from __future__ import annotations

from functools import lru_cache
import importlib.util
from pathlib import Path
from typing import Any

from app.core.config import get_settings

NOT_CONFIGURED = "MODEL_NOT_CONFIGURED"


@lru_cache(maxsize=2)
def _load_local_classifier(path: str):
    # Imports and model weights are lazy so the normal rule-based path stays lightweight.
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(
        path, local_files_only=True, trust_remote_code=False,
    )
    return pipeline("text-classification", model=model, tokenizer=tokenizer, device=-1)


def status() -> str:
    path = get_settings().ml_model_path.strip()
    if not path:
        return "NOT_CONFIGURED"
    if not Path(path).is_dir():
        return "UNAVAILABLE"
    if importlib.util.find_spec("transformers") is None or importlib.util.find_spec("torch") is None:
        return "UNAVAILABLE"
    return "CONFIGURED"


def predict(text: str) -> dict[str, Any]:
    path = get_settings().ml_model_path.strip()
    if not path:
        return {"label": NOT_CONFIGURED, "probability": None, "model_name": None,
                "model_version": None,
                "message": "No local classifier is configured. Evidence-based verification does not depend on it."}
    if not Path(path).is_dir():
        return {"label": "MODEL_UNAVAILABLE", "probability": None, "model_name": None,
                "model_version": None, "message": "ML_MODEL_PATH must point to a local model directory."}
    try:
        classifier = _load_local_classifier(str(Path(path).resolve()))
        result = classifier(text[:20_000], truncation=True, max_length=512, top_k=1)
        prediction = result[0] if isinstance(result, list) else result
        config = classifier.model.config
        model_name = str(getattr(config, "_name_or_path", Path(path).name))
        model_version = (str(getattr(config, "_commit_hash", "")) or
                         str(getattr(config, "name_or_path", "")) or None)
        return {"label": str(prediction["label"]), "probability": float(prediction["score"]),
                "model_name": model_name, "model_version": model_version,
                "message": "Optional local model output for text triage only; it does not determine the evidence verdict."}
    except ImportError:
        message = "Install the optional local-model dependencies listed in backend/requirements-models.txt."
    except Exception as exc:
        message = f"Local classifier could not load or run ({type(exc).__name__}). Check the model directory and labels."
    return {"label": "MODEL_UNAVAILABLE", "probability": None, "model_name": None,
            "model_version": None, "message": message}
