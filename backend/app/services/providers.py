"""Provider wiring. DEMO mode uses the labelled mock corpus; LIVE mode uses real providers and never falls back to demo."""
from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings, get_settings
from app.services.factcheck import FactCheckProvider, GoogleFactCheckProvider, MockFactCheckProvider, TavilyFactCheckProvider, UnconfiguredFactCheckProvider
from app.services.search import (
    MockSearchProvider,
    RealSearchProvider,
    SearchProvider,
    TavilySearchProvider,
)


@dataclass
class ProviderBundle:
    search: SearchProvider
    factcheck: FactCheckProvider



def build_providers(s: Settings) -> ProviderBundle:
    if s.data_mode == "DEMO":
        return ProviderBundle(MockSearchProvider(), MockFactCheckProvider())

    search = TavilySearchProvider(
        s.search_api_key,
        timeout=s.search_timeout_s,
        min_interval=s.search_min_interval_s,
    )

    fc: FactCheckProvider = (
        GoogleFactCheckProvider(
            s.factcheck_api_key,
            timeout=s.search_timeout_s,
        )
        if s.factcheck_api_key
        else TavilyFactCheckProvider(search)
        if s.search_api_key
        else UnconfiguredFactCheckProvider()
    )

    return ProviderBundle(search, fc)


_bundle: ProviderBundle | None = None


def get_providers() -> ProviderBundle:
    """FastAPI dependency (overridable in tests)."""
    global _bundle
    if _bundle is None:
        _bundle = build_providers(get_settings())
    return _bundle
