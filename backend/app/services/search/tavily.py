
"""Tavily Search API provider for VERITAS AI."""
from __future__ import annotations

import time
from urllib.parse import urlparse
from typing import Any

import httpx

from .base import (
    ProviderError,
    RawResult,
    ResultKind,
    SearchOptions,
    SearchProvider,
)


class TavilySearchProvider(SearchProvider):
    name = "tavily"
    is_demo = False
    BASE = "https://api.tavily.com/search"

    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 10.0,
        min_interval: float = 1.1,
        client: httpx.Client | None = None,
        sleep=time.sleep,
    ) -> None:
        if not api_key:
            raise ProviderError(
                "NOT_CONFIGURED",
                "No Tavily API key is configured.",
                self.name,
            )
        self._key = api_key
        self._timeout = timeout
        self._min_interval = min_interval
        self._client = client or httpx.Client()
        self._sleep = sleep
        self._last = 0.0

    def search(
        self,
        query: str,
        options: SearchOptions | None = None,
        kind: ResultKind = "WEB",
        *,
        include_domains: list[str] | None = None,
    ) -> list[RawResult]:
        options = options or SearchOptions()
        wait = self._min_interval - (time.monotonic() - self._last)
        if wait > 0:
            self._sleep(wait)
        self._last = time.monotonic()

        payload: dict[str, Any] = {
            "api_key": self._key,
            "query": query[:400],
            "search_depth": "basic",
            "max_results": max(1, min(options.max_results, 20)),
            "include_answer": False,
            "include_raw_content": False,
            "topic": "news" if kind == "NEWS" else "general",
        }
        if options.recent_days:
            payload["days"] = max(1, options.recent_days)
        if include_domains:
            payload["include_domains"] = include_domains
            payload["include_domains_mode"] = "restrict"

        try:
            response = self._client.post(
                self.BASE,
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "TIMEOUT", "Tavily search timed out.", self.name
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "UNAVAILABLE", "Tavily search could not be reached.", self.name
            ) from exc

        if response.status_code in (401, 403):
            raise ProviderError(
                "AUTH", "Tavily rejected the API key.", self.name
            )
        if response.status_code == 429:
            raise ProviderError(
                "QUOTA_EXCEEDED",
                "Tavily rate limit or quota exceeded.",
                self.name,
            )
        if response.status_code >= 500:
            raise ProviderError(
                "UNAVAILABLE",
                f"Tavily returned an error ({response.status_code}).",
                self.name,
            )
        if response.status_code != 200:
            raise ProviderError(
                "BAD_RESPONSE",
                f"Unexpected Tavily response ({response.status_code}).",
                self.name,
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError(
                "BAD_RESPONSE", "Tavily returned invalid JSON.", self.name
            ) from exc

        items = data.get("results") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ProviderError(
                "BAD_RESPONSE",
                "Tavily returned an unexpected response format.",
                self.name,
            )

        results: list[RawResult] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            url = item.get("url")
            title = item.get("title")
            if not isinstance(url, str) or not url.startswith(("https://", "http://")):
                continue
            if not isinstance(title, str) or not title.strip():
                continue

            hostname = urlparse(url).hostname
            published = item.get("published_date")
            results.append(
                RawResult(
                    title=title.strip(),
                    url=url,
                    snippet=(
                        item.get("content", "").strip()
                        if isinstance(item.get("content"), str)
                        else ""
                    ),
                    published_raw=published if isinstance(published, str) else None,
                    publisher=hostname,
                    hostname=hostname,
                    result_kind="NEWS" if kind == "NEWS" else "WEB",
                    provider=self.name,
                    is_demo=False,
                    extra={
                        "score": item.get("score"),
                        "raw_content_included": False,
                    },
                )
            )
        return results
