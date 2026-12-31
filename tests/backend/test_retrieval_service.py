import pytest

from app.services.evidence import RetrievalService
from app.services.evidence.queries import ClaimInput
from app.services.evidence.service import DEMO_NOTICE, UNAVAILABLE_NOTICE
from app.services.factcheck import FactCheckProvider, MockFactCheckProvider
from app.services.search import MockSearchProvider, ProviderError, RawResult, SearchProvider

CLAIM = ClaimInput(text="The government will provide free electricity to every household from January 2027.", claim_type="POLICY",
                   canonical={"subject": "Government", "object": "free electricity to every household"},
                   dates=[{"raw": "January 2027", "kind": "MONTH_YEAR", "iso": "2027-01"}])


class FailingSearch(SearchProvider):
    name = "failing"

    def __init__(self, kind="UNAVAILABLE"):
        self.kind, self.calls = kind, []

    def search(self, query, options=None, kind="WEB"):
        self.calls.append(query)
        raise ProviderError(self.kind, "boom", self.name)


class RecordingSearch(SearchProvider):
    name = "recording"

    def __init__(self):
        self.calls = []

    def search(self, query, options=None, kind="WEB"):
        self.calls.append(query)
        return [RawResult(title=f"Result for {query}", url=f"https://site{len(self.calls)}.com/p", snippet="s", published_raw=None,
                          publisher=None, hostname=None, result_kind=kind, provider=self.name, is_demo=False)]


class FailingFC(FactCheckProvider):
    name = "failing-fc"

    def __init__(self, kind="UNAVAILABLE"):
        self.kind = kind

    def search_fact_checks(self, claim_text, options=None):
        raise ProviderError(self.kind, "fc down", self.name)


class EmptyFC(FactCheckProvider):
    name = "empty-fc"

    def search_fact_checks(self, claim_text, options=None):
        return []


def test_demo_run_is_labelled_and_finds_support_and_skeptic_results():
    r = RetrievalService(MockSearchProvider(), MockFactCheckProvider()).retrieve(CLAIM)
    assert r.status == "COMPLETED" and r.data_mode == "DEMO" and DEMO_NOTICE in r.notices
    assert all(e.is_demo and e.url is None for e in r.evidence)
    modes = {m["mode"] for e in r.evidence for m in e.matched_queries}
    assert {"SUPPORT", "SKEPTIC"} <= modes
    assert any(e.kind == "FACT_CHECK" for e in r.evidence)


def test_both_query_modes_are_actually_sent_to_the_provider():
    p = RecordingSearch()
    RetrievalService(p, EmptyFC()).retrieve(CLAIM)
    assert any(c.endswith(" false") for c in p.calls) and any("fact check" in c for c in p.calls) and len(p.calls) >= 4


def test_total_failure_returns_explicit_failed_state_without_fabrication():
    r = RetrievalService(FailingSearch(), FailingFC()).retrieve(CLAIM)
    assert r.status == "FAILED" and r.evidence == []
    assert UNAVAILABLE_NOTICE in r.notices and DEMO_NOTICE not in r.notices
    assert all(l.status == "ERROR" and l.error_kind == "UNAVAILABLE" for l in r.queries)
    assert r.factcheck["status"] == "ERROR"


def test_search_failure_with_working_factcheck_is_partial_and_keeps_factchecks():
    r = RetrievalService(FailingSearch(), MockFactCheckProvider()).retrieve(CLAIM)
    assert r.status == "PARTIAL" and UNAVAILABLE_NOTICE in r.notices
    assert r.evidence and all(e.kind == "FACT_CHECK" for e in r.evidence)


def test_factcheck_failure_does_not_stop_search_and_is_reported():
    r = RetrievalService(RecordingSearch(), FailingFC()).retrieve(CLAIM)
    assert r.status == "PARTIAL" and r.evidence
    assert any("Fact-check search was unavailable" in n for n in r.notices)


def test_unconfigured_factcheck_is_reported_as_not_configured():
    r = RetrievalService(RecordingSearch(), FailingFC("NOT_CONFIGURED")).retrieve(CLAIM)
    assert r.factcheck["status"] == "NOT_CONFIGURED"


def test_quota_error_stops_further_queries():
    p = FailingSearch("QUOTA_EXCEEDED")
    r = RetrievalService(p, EmptyFC()).retrieve(CLAIM)
    assert len(p.calls) == 1
    assert [l.status for l in r.queries][0] == "ERROR" and all(l.status == "SKIPPED" for l in r.queries[1:])


def test_partial_query_failure_is_flagged():
    class Flaky(RecordingSearch):
        def search(self, query, options=None, kind="WEB"):
            if len(self.calls) == 1:
                self.calls.append(query)
                raise ProviderError("TIMEOUT", "slow", self.name)
            return super().search(query, options, kind)

    r = RetrievalService(Flaky(), EmptyFC()).retrieve(CLAIM)
    assert r.status == "PARTIAL" and any("incomplete" in n for n in r.notices)


def test_no_matching_documents_is_an_honest_empty_result():
    c = ClaimInput(text="Quantum lattice simulations converged overnight.")
    r = RetrievalService(MockSearchProvider(), MockFactCheckProvider()).retrieve(c)
    assert r.status == "COMPLETED" and r.evidence == []
