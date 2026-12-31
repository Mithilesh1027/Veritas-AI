"""Compatibility interface for the optional local text-triage classifier."""
from typing import Protocol

from app.schemas.claims import MlSignal
from app.services.ml.classifier import predict


class ClassifierService(Protocol):
    def predict(self, text: str) -> MlSignal: ...


class LocalClassifier:
    """Use configured local inference or return the explicit unconfigured state."""

    def predict(self, text: str) -> MlSignal:
        return MlSignal(**predict(text))


def get_classifier() -> ClassifierService:
    return LocalClassifier()
