import httpx
import pytest

from app.services.factcheck import GoogleFactCheckProvider, MockFactCheckProvider, UnconfiguredFactCheckProvider
from app.services.search import MockSearchProvider, ProviderError, RealSearchProvider, SearchOptions

KEY = "SECRET-KEY-123"


def brave(handler, **kw):
    return RealSearchProvider(KEY, min_interval=0, client=httpx.Client(transport=httpx.MockTransport(handler)), **kw)


def google(handler):
    return GoogleFactCheckProvider(KEY, client=httpx.Client(transport=httpx.MockTransport(handler)))


NEWS = {"type": "news", "results": [
    {"type": "news_result", "title": "Rail <strong>project</strong> &amp; jobs", "url": "https://news.example.com/a?utm_source=x",
     "description": "A <b>description</b> here.", "page_age": "2026-01-15T14:30:00", "age": "2 days ago",
     "meta_url": {"hostname": "news.example.com", "netloc": "news.example.com"}},
    {"title": "", "url": "https://bad.example.com"},       # skipped: no title
    {"title": "No url"},                                   # skipped: no url
]}


def test_news_search_request_and_parsing():
    seen = {}

    def handler(req: httpx.Request):
        seen.update(path=req.url.path, token=req.headers["x-subscription-token"], q=req.url.params["q"], count=req.url.params["count"])
        return httpx.Response(200, json=NEWS)

    res = brave(handler).search_news("rail project", SearchOptions(max_results=7))
    assert seen == {"path": "/res/v1/news/search", "token": KEY, "q": "rail project", "count": "7"}
    assert len(res) == 1
    r = res[0]
    assert r.title == "Rail project & jobs" and r.snippet == "A description here."
    assert r.published_raw == "2026-01-15T14:30:00" and r.hostname == "news.example.com"
    assert r.result_kind == "NEWS" and r.is_demo is False and r.provider == "brave"


def test_web_search_uses_web_results_and_domain_operator():
    seen = {}

    def handler(req):
        seen.update(path=req.url.path, q=req.url.params["q"])
        return httpx.Response(200, json={"type": "search", "web": {"results": [{"title": "T", "url": "https://x.gov.in/p", "description": "d"}]}})

    res = brave(handler).search_domain("gov.in", "railway budget")
    assert seen == {"path": "/res/v1/web/search", "q": "site:gov.in railway budget"}
    assert res[0].result_kind == "WEB" and res[0].published_raw is None


def test_recent_days_maps_to_freshness():
    got = []
    brave(lambda req: (got.append(req.url.params.get("freshness")), httpx.Response(200, json={"type": "news", "results": []}))[1]).search_recent("q", days=7)
    assert got == ["pw"]


def test_zero_results_is_not_an_error():
    assert brave(lambda req: httpx.Response(200, json={"type": "search"})).search_claim("nothing") == []


@pytest.mark.parametrize("status,kind", [(401, "AUTH"), (403, "AUTH"), (429, "QUOTA_EXCEEDED"), (500, "UNAVAILABLE"), (418, "BAD_RESPONSE")])
def test_http_errors_map_to_explicit_kinds(status, kind):
    with pytest.raises(ProviderError) as e:
        brave(lambda req: httpx.Response(status)).search_claim("q")
    assert e.value.kind == kind


def test_malformed_responses_are_errors_not_empty_results():
    with pytest.raises(ProviderError) as e:
        brave(lambda req: httpx.Response(200, text="<html>")).search_claim("q")
    assert e.value.kind == "BAD_RESPONSE"
    with pytest.raises(ProviderError) as e:
        brave(lambda req: httpx.Response(200, json={"unexpected": 1})).search_claim("q")
    assert e.value.kind == "BAD_RESPONSE"


def test_timeout_and_network_errors_never_leak_the_key():
    def timeout(req):
        raise httpx.ReadTimeout("slow", request=req)

    def refused(req):
        raise httpx.ConnectError(f"cannot reach https://api.example.com/?key={KEY}", request=req)

    with pytest.raises(ProviderError) as e:
        brave(timeout).search_claim("q")
    assert e.value.kind == "TIMEOUT"
    with pytest.raises(ProviderError) as e:
        brave(refused).search_claim("q")
    assert e.value.kind == "UNAVAILABLE" and KEY not in e.value.message and KEY not in repr(e.value)


def test_missing_key_is_not_configured():
    with pytest.raises(ProviderError) as e:
        RealSearchProvider("")
    assert e.value.kind == "NOT_CONFIGURED"


def test_requests_are_spaced_to_respect_rate_limits(monkeypatch):
    waits = []
    p = RealSearchProvider(KEY, min_interval=5.0, sleep=waits.append,
                           client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"type": "search"}))))
    p.search_claim("a")
    p.search_claim("b")
    assert len(waits) >= 1 and 0 < waits[-1] <= 5.0


GC = {"claims": [{"text": "Free power for all", "claimant": "Viral post", "claimDate": "2026-09-01T00:00:00Z",
                  "claimReview": [{"publisher": {"name": "Check Desk", "site": "checkdesk.example.org"},
                                   "url": "https://checkdesk.example.org/r/1", "title": "Is power free?",
                                   "reviewDate": "2026-09-05T00:00:00Z", "textualRating": "Misleading", "languageCode": "en"}]}]}


def test_google_factcheck_parsing_and_key_in_query_only():
    seen = {}

    def handler(req):
        seen.update(path=req.url.path, key=req.url.params["key"], q=req.url.params["query"])
        return httpx.Response(200, json=GC)

    r = google(handler).search_fact_checks("free power")[0]
    assert seen["path"] == "/v1alpha1/claims:search" and seen["key"] == KEY and seen["q"] == "free power"
    assert r.result_kind == "FACT_CHECK" and r.publisher == "Check Desk" and r.extra["rating"] == "Misleading"
    assert r.hostname == "checkdesk.example.org" and r.published_raw == "2026-09-05T00:00:00Z"


def test_google_empty_object_means_no_factchecks():
    assert google(lambda req: httpx.Response(200, json={})).search_fact_checks("x") == []


@pytest.mark.parametrize("status,kind", [(400, "AUTH"), (403, "AUTH"), (429, "QUOTA_EXCEEDED"), (503, "UNAVAILABLE")])
def test_google_errors_are_explicit_and_clean(status, kind):
    with pytest.raises(ProviderError) as e:
        google(lambda req: httpx.Response(status, json={"error": {"message": f"API key {KEY} invalid"}})).search_fact_checks("x")
    assert e.value.kind == kind and KEY not in e.value.message


def test_unconfigured_factcheck_fails_loudly():
    with pytest.raises(ProviderError) as e:
        UnconfiguredFactCheckProvider().search_fact_checks("x")
    assert e.value.kind == "NOT_CONFIGURED"


def test_mock_results_are_always_labelled_demo_and_have_no_url():
    res = MockSearchProvider().search_news("government free electricity households 2027")
    assert res and all(r.is_demo and r.url is None for r in res)
    fcs = MockFactCheckProvider().search_fact_checks("Government will provide free electricity to every household")
    assert fcs and all(r.is_demo and r.url is None and r.result_kind == "FACT_CHECK" for r in fcs)


def test_mock_returns_nothing_for_unrelated_queries():
    assert MockSearchProvider().search_news("quantum chromodynamics lattice simulation") == []
    assert MockSearchProvider().search_domain("gov.in", "railway budget") == []
