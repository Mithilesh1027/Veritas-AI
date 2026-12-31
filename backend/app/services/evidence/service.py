"""RetrievalService: runs query generation, support/skeptic search, fact-check search, normalization and dedup.

Failure policy: every provider failure is recorded as an explicit state. Nothing is substituted for a failed provider."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from app.services.factcheck.base import FactCheckProvider
from app.services.search.base import ProviderError, SearchOptions, SearchProvider

from .dedup import dedupe
from .normalize import NormalizedEvidence, normalize_result
from .queries import ClaimInput, SearchQuery, factcheck_query, generate_queries

UNAVAILABLE_NOTICE = "Live evidence retrieval is currently unavailable."
DEMO_NOTICE = "DEMO DATA – NOT LIVE EVIDENCE"


@dataclass
class QueryLog:
    query: SearchQuery
    status: str = "OK"  # OK | ERROR | SKIPPED
    result_count: int = 0
    error_kind: str | None = None
    error_message: str | None = None


@dataclass
class RetrievalResult:
    status: str  # COMPLETED | PARTIAL | FAILED
    data_mode: str
    search_provider: str
    factcheck_provider: str
    queries: list[QueryLog]
    factcheck: dict[str, Any]
    evidence: list[NormalizedEvidence]
    notices: list[str] = field(default_factory=list)
    duration_ms: int = 0


class RetrievalService:
    def __init__(self, search: SearchProvider, factcheck: FactCheckProvider, *, max_queries: int = 6,
                 results_per_query: int = 10, language: str = "en") -> None:
        self.search, self.factcheck = search, factcheck
        self.max_queries, self.opts = max_queries, SearchOptions(max_results=results_per_query, language=language)

    def _run_query(self, q: SearchQuery) -> list:
        if q.method == "news":
            return self.search.search_news(q.text, self.opts)
        if q.method == "domain" and q.domain:
            return self.search.search_domain(q.domain, q.text, self.opts)
        return self.search.search_claim(q.text, self.opts)

    def retrieve(self, claim: ClaimInput) -> RetrievalResult:
        t0 = time.perf_counter()
        logs: list[QueryLog] = []
        items: list[NormalizedEvidence] = []
        halt: ProviderError | None = None
        for q in generate_queries(claim, self.max_queries):
            log = QueryLog(q)
            logs.append(log)
            if halt:
                log.status, log.error_kind, log.error_message = "SKIPPED", halt.kind, "Skipped after a provider failure that would repeat."
                continue
            try:
                raws = self._run_query(q)
            except ProviderError as exc:
                log.status, log.error_kind, log.error_message = "ERROR", exc.kind, exc.message
                if exc.kind in ("QUOTA_EXCEEDED", "AUTH", "NOT_CONFIGURED"):
                    halt = exc
                continue
            log.result_count = len(raws)
            for r in raws:
                n = normalize_result(r, q.id, q.mode)
                if n:
                    items.append(n)

        fq = factcheck_query(claim)
        fc: dict[str, Any] = {"status": "OK", "result_count": 0, "error_kind": None, "message": None}
        try:
            for r in self.factcheck.search_fact_checks(fq.text, self.opts):
                n = normalize_result(r, fq.id, fq.mode)
                if n:
                    items.append(n)
                    fc["result_count"] += 1
        except ProviderError as exc:
            fc.update(status="NOT_CONFIGURED" if exc.kind == "NOT_CONFIGURED" else "ERROR", error_kind=exc.kind,
                      message=f"Fact-check search was unavailable: {exc.message}")

        search_ok = any(l.status == "OK" for l in logs)
        fc_ok = fc["status"] == "OK"
        status = "FAILED" if not (search_ok or fc_ok) else (
            "COMPLETED" if all(l.status == "OK" for l in logs) and fc_ok else "PARTIAL")
        notices: list[str] = []
        demo = self.search.is_demo
        if demo:
            notices.append(DEMO_NOTICE)
        if not search_ok:
            notices.append(UNAVAILABLE_NOTICE)
        if not fc_ok:
            notices.append(fc["message"])
        if any(l.status == "ERROR" for l in logs) and search_ok:
            notices.append("Some evidence searches failed, so the results below may be incomplete.")
        return RetrievalResult(
            status=status, data_mode="DEMO" if demo else "LIVE", search_provider=self.search.name,
            factcheck_provider=self.factcheck.name, queries=logs, factcheck=fc, evidence=dedupe(items),
            notices=notices, duration_ms=int((time.perf_counter() - t0) * 1000))
