from datetime import datetime, timezone
from types import SimpleNamespace

from app.api.evidence import (_phase4_report, retrieval_out, verification_report_json, verification_report_markdown)
from app.services.evidence.assessment import assess_claim, assess_source, lexical_relevance


CLAIM = "The Riverdale bridge opened in June 2025."


def test_explicit_supporting_snippet_is_supporting():
    assert assess_source(CLAIM, title="Riverdale bridge opening confirmed", snippet="The Riverdale bridge opened in June 2025.") == "SUPPORTING"


def test_explicit_contradiction_is_contradicting_even_if_found_by_support_search():
    # Search mode is intentionally absent from the assessor and cannot determine stance.
    assert assess_source(CLAIM, title="Riverdale transport update", snippet="The Riverdale bridge did not open in June 2025.") == "CONTRADICTING"


def test_insufficient_source_content_is_inconclusive():
    assert assess_source(CLAIM, title="Riverdale transport update", snippet="Officials met on Tuesday.") == "INCONCLUSIVE"
    assert assess_source(CLAIM, title="Riverdale bridge opening is not confirmed", snippet=f"{CLAIM} This has not been confirmed.") == "INCONCLUSIVE"
    assert assess_source(CLAIM, title="Riverdale bridge claim is not false", snippet=CLAIM) == "INCONCLUSIVE"
    unrelated_denial = (
        "The Riverdale bridge opened in June 2025. "
        "Officials did not open a hearing in June 2025."
    )
    assert assess_source(CLAIM, title="Riverdale transport update", snippet=unrelated_denial) == "INCONCLUSIVE"


def test_factcheck_rating_and_claim_level_summary_are_traceable():
    stance = assess_source(CLAIM, title="Review", snippet="", factcheck={"claim_reviewed": CLAIM, "rating": "False"})
    assert stance == "CONTRADICTING"
    summary = assess_claim([
        {"evidence_id": "a", "title": "A", "url": "https://example.com/a", "relationship": "SUPPORTING", "duplicate_status": "UNIQUE"},
        {"evidence_id": "b", "title": "B", "url": "https://example.com/b", "relationship": "CONTRADICTING", "duplicate_status": "UNIQUE"},
    ])
    assert summary["verdict"] == "CONFLICTING_EVIDENCE"
    assert "disagree" in summary["explanation"]
    assert summary["evidence_links"][0]["url"] == "https://example.com/a"


def test_demo_evidence_is_never_assessed_as_real_or_counted_toward_verdict():
    assert assess_source(CLAIM, title="Riverdale bridge opening confirmed", snippet=CLAIM, is_demo=True) == "INCONCLUSIVE"
    summary = assess_claim([
        {"evidence_id": "demo", "title": "Demo", "url": None, "relationship": "SUPPORTING", "is_demo": True},
    ])
    assert summary["verdict"] == "NOT_ENOUGH_EVIDENCE"
    assert summary["counts"] == {"supporting": 0, "contradicting": 0, "inconclusive": 0}
    assert "excluded" in summary["explanation"]


def test_factcheck_rating_requires_a_close_claim_match():
    assert assess_source(CLAIM, factcheck={"claim_reviewed": "Unrelated news story", "rating": "False"}) == "INCONCLUSIVE"


def test_lexical_relevance_is_text_overlap_not_a_stance_or_verdict():
    assert lexical_relevance(CLAIM, snippet=CLAIM) == 1.0
    assert lexical_relevance(CLAIM, snippet="A cricket match is planned next week.") == 0.0
    # A lexical match does not determine the source relationship.
    assert assess_source(CLAIM, snippet=CLAIM) == "INCONCLUSIVE"


def test_retrieval_response_assesses_sources_without_mutating_stored_relationships():
    now = datetime.now(timezone.utc)

    def evidence(evidence_id, *, title, snippet, is_demo=False):
        return SimpleNamespace(
            id=evidence_id, kind="WEB", provider="test", is_demo=is_demo, title=title,
            url=None if is_demo else "https://example.test/source", domain="example.test", publisher="Example",
            snippet=snippet, published_at=now, date_precision=None, date_source=None,
            domain_category="UNKNOWN", source_type="UNKNOWN", source_type_basis="test fixture",
            relationship_="UNASSESSED", relevance=None, retrieved_via=[], duplicate_of_id=None,
            duplicate_similarity=None, duplicate_reason=None, factcheck=None, retrieved_at=now,
        )

    source = evidence("source-1", title="Riverdale bridge opening confirmed", snippet=CLAIM)
    demo = evidence("demo-1", title="Riverdale bridge opening is false", snippet=CLAIM, is_demo=True)
    run = SimpleNamespace(
        evidence=[source, demo], id="run-1", claim_id="claim-1", status="COMPLETED", data_mode="DEMO",
        search_provider="test", factcheck_provider="none", queries=[], factcheck={"status": "OK", "result_count": 0},
        notices=[], duration_ms=1, created_at=now,
    )

    claim_dates = [{"iso": "2025-06-01"}]
    response = retrieval_out(run, CLAIM, claim_dates)

    assert [item.relationship for item in response.evidence] == ["SUPPORTING", "INCONCLUSIVE"]
    assert "SUPPORTS" in response.evidence[0].assessment_explanation
    assert "Fictional demo" in response.evidence[1].assessment_explanation
    # One current, independent source is included, but the documented posterior threshold
    # avoids issuing a final verdict from only one source.
    assert response.claim_assessment.verdict == "NOT_ENOUGH_EVIDENCE"
    assert response.claim_assessment.counts.supporting == 1
    assert response.evidence[0].used_in_verdict is True
    report = _phase4_report(run, CLAIM, claim_dates)
    markdown = report.to_markdown()
    assert "**source-1**" in markdown and "source-1" in markdown
    assert "**demo-1**" not in markdown
    assert "## Evidence considered but excluded" in markdown
    assert response.claim_assessment.counts.contradicting == 0
    assert response.evidence[0].relevance is not None
    assert 0.15 <= response.evidence[0].relevance <= 1.0
    assert len(response.claim_assessment.evidence_links) == 2
    assert source.relationship_ == demo.relationship_ == "UNASSESSED"

    class FakeDB:
        def get(self, model, key):
            return SimpleNamespace(id="claim-1", text=CLAIM, dates=claim_dates) if model.__name__ == "Claim" else run

        def scalar(self, _query):
            return run

    json_report = verification_report_json("claim-1", "run-1", FakeDB())
    assert {item["evidence_id"] for item in json_report["evidence"]} == {"source-1", "demo-1"}
    markdown_response = verification_report_markdown("claim-1", "run-1", FakeDB())
    assert markdown_response.media_type == "text/plain"
    assert b"source-1" in markdown_response.body
    assert b"demo-1" in markdown_response.body
