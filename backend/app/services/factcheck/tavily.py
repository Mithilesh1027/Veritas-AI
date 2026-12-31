"""Discover fact-check articles through Tavily, without claiming a structured rating."""
from __future__ import annotations

from urllib.parse import urlsplit

from app.services.search.base import RawResult, SearchOptions
from app.services.search.tavily import TavilySearchProvider

from .base import FactCheckProvider


class TavilyFactCheckProvider(FactCheckProvider):
    """Search established fact-check publishers; returned excerpts are discovery leads only."""

    name = "tavily-factcheck-discovery"
    DOMAINS = (
        "snopes.com", "politifact.com", "factcheck.org", "fullfact.org", "boomlive.in",
        "altnews.in", "factly.in", "newschecker.in", "factcheck.afp.com", "vishvasnews.com",
        "leadstories.com",
    )

    def __init__(self, search: TavilySearchProvider) -> None:
        self._search = search

    def search_fact_checks(self, claim_text: str, options: SearchOptions | None = None) -> list[RawResult]:
        opts = options or SearchOptions()
        found = self._search.search(
            f'"{claim_text[:300]}" fact check', opts, "WEB", include_domains=list(self.DOMAINS)
        )
        out: list[RawResult] = []
        for item in found:
            if not item.url:
                continue
            try:
                host = (urlsplit(item.url).hostname or "").lower().removeprefix("www.")
            except ValueError:
                continue
            if not any(host == domain or host.endswith("." + domain) for domain in self.DOMAINS):
                continue
            out.append(RawResult(
                title=item.title,
                url=item.url,
                snippet=item.snippet,
                published_raw=item.published_raw,
                publisher=item.publisher or host,
                hostname=host,
                result_kind="FACT_CHECK",
                provider=self.name,
                is_demo=False,
                extra={"factcheck_mode": "DISCOVERY_ONLY", "structured_rating_available": False},
            ))
        return out[: max(1, min(opts.max_results, 20))]
