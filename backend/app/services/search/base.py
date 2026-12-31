"""Provider abstractions for web/news search. Providers return RawResult objects and raise ProviderError on failure.

Rule: a provider never invents results. Failures are explicit errors, never silently replaced by other data.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

ErrorKind = Literal["NOT_CONFIGURED", "AUTH", "QUOTA_EXCEEDED", "TIMEOUT", "UNAVAILABLE", "BAD_RESPONSE"]
ResultKind = Literal["WEB", "NEWS", "FACT_CHECK"]


class ProviderError(Exception):
    """Explicit failure state of an external provider. ``message`` is safe to show (never contains keys or URLs)."""

    def __init__(self, kind: ErrorKind, message: str, provider: str = "") -> None:
        super().__init__(message)
        self.kind: ErrorKind = kind
        self.message = message
        self.provider = provider


@dataclass(frozen=True)
class SearchOptions:
    max_results: int = 10
    recent_days: int | None = None
    language: str = "en"


@dataclass
class RawResult:
    title: str
    url: str | None
    snippet: str
    published_raw: str | None
    publisher: str | None
    hostname: str | None
    result_kind: ResultKind
    provider: str
    is_demo: bool
    extra: dict[str, Any] = field(default_factory=dict)  # provider-supplied provenance, stored for audit


class SearchProvider(ABC):
    name: str = "abstract"
    is_demo: bool = False

    @abstractmethod
    def search(self, query: str, options: SearchOptions | None = None, kind: ResultKind = "WEB") -> list[RawResult]:
        """Run one query. kind is WEB or NEWS."""

    def search_claim(self, query: str, options: SearchOptions | None = None) -> list[RawResult]:
        return self.search(query, options, "WEB")

    def search_news(self, query: str, options: SearchOptions | None = None) -> list[RawResult]:
        return self.search(query, options, "NEWS")

    def search_recent(self, query: str, days: int = 7, options: SearchOptions | None = None) -> list[RawResult]:
        o = options or SearchOptions()
        return self.search(query, SearchOptions(o.max_results, days, o.language), "NEWS")

    def search_domain(self, domain: str, query: str, options: SearchOptions | None = None) -> list[RawResult]:
        return self.search(f"site:{domain} {query}", options, "WEB")
