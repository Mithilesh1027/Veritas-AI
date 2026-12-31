from __future__ import annotations

from abc import ABC, abstractmethod

from app.services.search.base import ProviderError, RawResult, SearchOptions


class FactCheckProvider(ABC):
    name: str = "abstract"
    is_demo: bool = False

    @abstractmethod
    def search_fact_checks(self, claim_text: str, options: SearchOptions | None = None) -> list[RawResult]:
        """Find existing fact-checks. Results are evidence from a publisher, not ground truth."""


class UnconfiguredFactCheckProvider(FactCheckProvider):
    """Used in LIVE mode when no fact-check key exists. Fails explicitly; never falls back to demo data."""
    name = "none"

    def search_fact_checks(self, claim_text: str, options: SearchOptions | None = None) -> list[RawResult]:
        raise ProviderError("NOT_CONFIGURED", "No fact-check API key is configured.", self.name)
