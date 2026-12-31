import pytest

from app.main import app
from app.services.factcheck import UnconfiguredFactCheckProvider
from app.services.providers import ProviderBundle, get_providers
from app.services.search import ProviderError, SearchProvider

ELECTRICITY = "The government will provide free electricity to every household from January 2027."


def make_claim(client, text=ELECTRICITY):
    b = client.post("/api/analyze/claim", json={"claim": text}).json()
    assert b["claim_count"] >= 1, b
    return b["claims"][0]["claim_id"]


def test_demo_retrieval_end_to_end(client):
    cid = make_claim(client)
    r = client.post(f"/api/claims/{cid}/retrieve")
    assert r.status_code == 200
    b = r.json()
    assert b["status"] == "COMPLETED" and b["data_mode"] == "DEMO"
    assert "DEMO DATA – NOT LIVE EVIDENCE" in b["notices"]
    assert b["evidence"] and all(e["is_demo"] and e["url"] is None for e in b["evidence"])
    assert all(e["relationship"] in {"SUPPORTING", "CONTRADICTING", "INCONCLUSIVE"} and 0 <= e["relevance"] <= 1 for e in b["evidence"])
    assert b["claim_assessment"]["verdict"] in {"SUPPORTED", "REFUTED", "CONFLICTING_EVIDENCE", "NOT_ENOUGH_EVIDENCE"}
    assert len(b["claim_assessment"]["evidence_links"]) == len(b["evidence"])
    assert {q["mode"] for q in b["queries"]} >= {"SUPPORT", "SKEPTIC"}
    assert b["counts"]["fact_checks"] >= 1 and b["counts"]["total"] == len(b["evidence"])
    assert any(e["duplicate_status"] == "POSSIBLE_DUPLICATE" for e in b["evidence"])
    ids = {e["evidence_id"] for e in b["evidence"]}
    assert all(e["duplicate_of"] in ids for e in b["evidence"] if e["duplicate_of"])
    assert b["counts"]["unique"] + b["counts"]["possible_duplicates"] == b["counts"]["total"]


def test_evidence_is_stored_and_retrievable(client):
    cid = make_claim(client)
    assert client.get(f"/api/claims/{cid}/evidence").json()["retrieval"] is None
    first = client.post(f"/api/claims/{cid}/retrieve").json()
    got = client.get(f"/api/claims/{cid}/evidence").json()
    assert got["run_count"] == 1 and got["retrieval"] == first
    second = client.post(f"/api/claims/{cid}/retrieve").json()
    assert second["retrieval_id"] != first["retrieval_id"]
    got = client.get(f"/api/claims/{cid}/evidence").json()
    assert got["run_count"] == 2 and got["retrieval"]["retrieval_id"] == second["retrieval_id"]
    old = client.get(f"/api/claims/{cid}/evidence", params={"run_id": first["retrieval_id"]}).json()
    assert old["retrieval"] == first


def test_unknown_ids_404(client):
    assert client.post("/api/claims/nope/retrieve").status_code == 404
    assert client.get("/api/claims/nope/evidence").status_code == 404
    cid = make_claim(client)
    assert client.get(f"/api/claims/{cid}/evidence", params={"run_id": "nope"}).status_code == 404


def test_claim_without_demo_matches_returns_empty_not_invented(client):
    cid = make_claim(client, "The observatory recorded a gamma ray burst on 3 March 2026.")
    b = client.post(f"/api/claims/{cid}/retrieve").json()
    assert b["evidence"] == [] and b["status"] == "COMPLETED"


def test_full_article_text_is_fetched_once_and_saved_for_evidence(client, monkeypatch):
    from app.api import evidence as evidence_api
    from app.db.session import SessionLocal
    from app.models import Evidence
    from app.services.article_fetch import FetchedArticle

    cid = make_claim(client)
    run = client.post(f"/api/claims/{cid}/retrieve").json()
    evidence_id = run["evidence"][0]["evidence_id"]
    with SessionLocal() as db:
        item = db.get(Evidence, evidence_id)
        item.is_demo = False
        item.url = "https://news.example/story"
        db.commit()

    calls = []
    monkeypatch.setattr(evidence_api, "fetch_article", lambda url: (
        calls.append(url) or FetchedArticle("A real headline", "The complete article body.", url)
    ))
    path = f"/api/claims/{cid}/evidence/{evidence_id}/article-text"
    first = client.post(path)
    assert first.status_code == 200
    assert first.json()["text"] == "The complete article body."
    assert first.json()["title"] == "A real headline"
    second = client.post(path)
    assert second.status_code == 200 and second.json()["text"] == first.json()["text"]
    assert calls == ["https://news.example/story"]
    refreshed = client.get(f"/api/claims/{cid}/evidence").json()["retrieval"]
    saved = next(item for item in refreshed["evidence"] if item["evidence_id"] == evidence_id)
    assert saved["article_text_saved"] is True


def test_full_article_text_rejects_demo_sources(client):
    cid = make_claim(client)
    run = client.post(f"/api/claims/{cid}/retrieve").json()
    evidence_id = run["evidence"][0]["evidence_id"]
    response = client.post(f"/api/claims/{cid}/evidence/{evidence_id}/article-text")
    assert response.status_code == 400


class _Down(SearchProvider):
    name = "brave"

    def search(self, query, options=None, kind="WEB"):
        raise ProviderError("UNAVAILABLE", "The search provider could not be reached.", self.name)


@pytest.fixture
def live_down():
    app.dependency_overrides[get_providers] = lambda: ProviderBundle(_Down(), UnconfiguredFactCheckProvider())
    yield
    app.dependency_overrides.pop(get_providers, None)


def test_live_failure_is_an_explicit_state_and_never_falls_back_to_demo(client, live_down):
    cid = make_claim(client)
    b = client.post(f"/api/claims/{cid}/retrieve").json()
    assert b["status"] == "FAILED" and b["data_mode"] == "LIVE"
    assert b["evidence"] == [] and b["counts"]["total"] == 0
    assert "Live evidence retrieval is currently unavailable." in b["notices"]
    assert "DEMO DATA – NOT LIVE EVIDENCE" not in b["notices"]
    assert all(q["status"] == "ERROR" and q["error_kind"] == "UNAVAILABLE" for q in b["queries"])
    assert b["factcheck"]["status"] == "NOT_CONFIGURED"
    stored = client.get(f"/api/claims/{cid}/evidence").json()["retrieval"]
    assert stored["status"] == "FAILED" and stored["evidence"] == []


def test_system_status_reports_backends(client):
    b = client.get("/api/system/status").json()
    assert b["search_backend"] == "mock-demo" and b["factcheck_backend"] == "mock-demo-factcheck"


def test_verification_report_endpoints_explain_exact_evidence_used(client):
    cid = make_claim(client)
    result = client.post(f"/api/claims/{cid}/retrieve").json()
    report = client.get(f"/api/claims/{cid}/verification-report.json", params={"run_id": result["retrieval_id"]})
    assert report.status_code == 200
    body = report.json()
    assert {item["evidence_id"] for item in body["evidence"]} == {item["evidence_id"] for item in result["evidence"]}
    markdown = client.get(f"/api/claims/{cid}/verification-report.md", params={"run_id": result["retrieval_id"]})
    assert markdown.status_code == 200
    assert "## Evidence used" in markdown.text
    assert "## Evidence considered but excluded" in markdown.text


def test_phase5_intelligence_is_read_only_and_uses_saved_evidence(client):
    cid = make_claim(client)
    retrieval = client.post(f"/api/claims/{cid}/retrieve").json()
    params = {"run_id": retrieval["retrieval_id"]}
    response = client.get(f"/api/claims/{cid}/intelligence", params=params)
    assert response.status_code == 200
    report = response.json()
    assert report["persistence"] == "ON_DEMAND_READ_ONLY"
    assert set(report["evidence_ids_analyzed"]) == {item["evidence_id"] for item in retrieval["evidence"] if not item["is_demo"]}
    assert set(report["excluded_demo_evidence_ids"]) == {item["evidence_id"] for item in retrieval["evidence"] if item["is_demo"]}
    assert report["source_independence"]["effective_sources"] <= report["source_independence"]["raw_sources"]
    assert report["evidence_graph"]["nodes"]
    assert report["timeline"]
    assert report["limitations"]
    # The snapshot is reconstructed in memory; reading it does not add a run or mutate evidence.
    assert client.get(f"/api/claims/{cid}/evidence").json()["run_count"] == 1


def test_phase5_intelligence_unknown_ids_return_404(client):
    assert client.get("/api/claims/missing/intelligence").status_code == 404
