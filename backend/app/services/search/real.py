"""RealSearchProvider backed by the Brave Search API (web + news endpoints).

Documented contract used here: GET {base}/web/search or /news/search, header X-Subscription-Token, params
q (<=400 chars), count (<=20), freshness (pd|pw|pm|py), search_lang. News results are in ``results``; web results in
``web.results``. HTTP 429 means rate/quota exceeded.
"""
from __future__ import annotations

import html
import re
import time
from typing import Any

import httpx

from .base import ProviderError, RawResult, ResultKind, SearchOptions, SearchProvider

_TAGS = re.compile(r"<[^>]+>")


def clean_text(s: Any) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAGS.sub("", s))).strip() if isinstance(s, str) else ""


def freshness_for(days: int | None) -> str | None:
    if not days:
        return None
    return "pd" if days <= 1 else "pw" if days <= 7 else "pm" if days <= 31 else "py"


class RealSearchProvider(SearchProvider):
    name = "brave"
    is_demo = False
    BASE = "https://api.search.brave.com/res/v1"

    def __init__(self, api_key: str, *, timeout: float = 10.0, min_interval: float = 1.1,
                 client: httpx.Client | None = None, sleep=time.sleep) -> None:
        if not api_key:
            raise ProviderError("NOT_CONFIGURED", "No search API key is configured.", self.name)
        self._key = api_key
        self._timeout = timeout
        self._min_interval = min_interval
        self._client = client or httpx.Client()
        self._sleep = sleep
        self._last = 0.0

    def _throttle(self) -> None:
        wait = self._min_interval - (time.monotonic() - self._last)
        if wait > 0:
            self._sleep(wait)
        self._last = time.monotonic()

    def search(self, query: str, options: SearchOptions | None = None, kind: ResultKind = "WEB") -> list[RawResult]:
        o = options or SearchOptions()
        news = kind == "NEWS"
        params: dict[str, Any] = {"q": query[:400], "count": max(1, min(o.max_results, 20)), "search_lang": o.language[:2]}
        fresh = freshness_for(o.recent_days)
        if fresh:
            params["freshness"] = fresh
        self._throttle()
        try:
            r = self._client.get(f"{self.BASE}/{'news' if news else 'web'}/search", params=params,
                                 headers={"X-Subscription-Token": self._key, "Accept": "application/json"},
                                 timeout=self._timeout)
        except httpx.TimeoutException as exc:
            raise ProviderError("TIMEOUT", "The search provider timed out.", self.name) from exc
        except httpx.HTTPError as exc:  # message deliberately omits the exception text (may contain the URL)
            raise ProviderError("UNAVAILABLE", "The search provider could not be reached.", self.name) from exc
        if r.status_code in (401, 403):
            raise ProviderError("AUTH", "The search provider rejected the API key.", self.name)
        if r.status_code == 429:
            raise ProviderError("QUOTA_EXCEEDED", "Search rate limit or quota exceeded.", self.name)
        if r.status_code >= 500:
            raise ProviderError("UNAVAILABLE", f"The search provider returned an error ({r.status_code}).", self.name)
        if r.status_code != 200:
            raise ProviderError("BAD_RESPONSE", f"Unexpected search response ({r.status_code}).", self.name)
        try:
            data = r.json()
        except ValueError as exc:
            raise ProviderError("BAD_RESPONSE", "The search provider returned invalid JSON.", self.name) from exc
        items = data.get("results") if news and isinstance(data, dict) else (
            (data.get("web") or {}).get("results") if isinstance(data, dict) else None)
        if items is None:
            if isinstance(data, dict) and data.get("type") in ("search", "news"):
                return []  # valid response with no results
            raise ProviderError("BAD_RESPONSE", "The search response had an unexpected shape.", self.name)
        if not isinstance(items, list):
            raise ProviderError("BAD_RESPONSE", "The search response had an unexpected shape.", self.name)
        out: list[RawResult] = []
        for it in items:
            if not isinstance(it, dict) or not it.get("url") or not it.get("title"):
                continue
            meta = it.get("meta_url") if isinstance(it.get("meta_url"), dict) else {}
            out.append(RawResult(
                title=clean_text(it["title"]), url=it["url"], snippet=clean_text(it.get("description")),
                published_raw=it.get("page_age") if isinstance(it.get("page_age"), str) else None,
                publisher=None, hostname=meta.get("hostname") or meta.get("netloc"),
                result_kind="NEWS" if news else "WEB", provider=self.name, is_demo=False,
                extra={"age": it.get("age")} if it.get("age") else {}))
        return out
