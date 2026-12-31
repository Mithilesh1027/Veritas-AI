"""Google Fact Check Tools API: GET https://factchecktools.googleapis.com/v1alpha1/claims:search

Documented response: {"claims":[{"text","claimant","claimDate","claimReview":[{"publisher":{"name","site"},
"url","title","reviewDate","textualRating","languageCode"}]}]}. An empty object means no matching fact-checks.
The key travels as a query parameter, so error messages never include request URLs.
"""
from __future__ import annotations

import httpx

from app.services.search.base import ProviderError, RawResult, SearchOptions
from app.services.search.real import clean_text

from .base import FactCheckProvider


class GoogleFactCheckProvider(FactCheckProvider):
    name = "google-factcheck"
    URL = "https://factchecktools.googleapis.com/v1alpha1/claims:search"

    def __init__(self, api_key: str, *, timeout: float = 10.0, client: httpx.Client | None = None) -> None:
        if not api_key:
            raise ProviderError("NOT_CONFIGURED", "No fact-check API key is configured.", self.name)
        self._key, self._timeout, self._client = api_key, timeout, client or httpx.Client()

    def search_fact_checks(self, claim_text: str, options: SearchOptions | None = None) -> list[RawResult]:
        o = options or SearchOptions()
        params = {"query": claim_text[:500], "languageCode": o.language, "pageSize": max(1, min(o.max_results, 20)), "key": self._key}
        try:
            r = self._client.get(self.URL, params=params, timeout=self._timeout)
        except httpx.TimeoutException as exc:
            raise ProviderError("TIMEOUT", "The fact-check provider timed out.", self.name) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("UNAVAILABLE", "The fact-check provider could not be reached.", self.name) from exc
        if r.status_code in (400, 401, 403):
            raise ProviderError("AUTH", "The fact-check provider rejected the request or API key.", self.name)
        if r.status_code == 429:
            raise ProviderError("QUOTA_EXCEEDED", "Fact-check quota exceeded.", self.name)
        if r.status_code >= 500:
            raise ProviderError("UNAVAILABLE", f"The fact-check provider returned an error ({r.status_code}).", self.name)
        if r.status_code != 200:
            raise ProviderError("BAD_RESPONSE", f"Unexpected fact-check response ({r.status_code}).", self.name)
        try:
            data = r.json()
        except ValueError as exc:
            raise ProviderError("BAD_RESPONSE", "The fact-check provider returned invalid JSON.", self.name) from exc
        if not isinstance(data, dict) or not isinstance(data.get("claims", []), list):
            raise ProviderError("BAD_RESPONSE", "The fact-check response had an unexpected shape.", self.name)
        out: list[RawResult] = []
        for c in data.get("claims", []):
            for rev in (c.get("claimReview") or []) if isinstance(c, dict) else []:
                if not isinstance(rev, dict) or not rev.get("url"):
                    continue
                pub = rev.get("publisher") if isinstance(rev.get("publisher"), dict) else {}
                out.append(RawResult(
                    title=clean_text(rev.get("title")) or clean_text(c.get("text")), url=rev["url"],
                    snippet=f"Claim reviewed: {clean_text(c.get('text'))}", published_raw=rev.get("reviewDate"),
                    publisher=pub.get("name"), hostname=pub.get("site"), result_kind="FACT_CHECK", provider=self.name,
                    is_demo=False, extra={"claim_reviewed": clean_text(c.get("text")), "claimant": c.get("claimant"),
                                          "claim_date": c.get("claimDate"), "rating": rev.get("textualRating"),
                                          "language": rev.get("languageCode")}))
        return out
