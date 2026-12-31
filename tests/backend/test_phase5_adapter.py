from datetime import datetime, timezone
from types import SimpleNamespace

from app.services.phase5_adapter import build_intelligence_snapshot


def test_phase5_snapshot_reconstructs_saved_evidence_without_persistence():
    claim_id, evidence_id = "claim-1", "evidence-1"
    claim = SimpleNamespace(id=claim_id, text="The Earth orbits the Sun.",
                            created_at=datetime(2026, 10, 25, tzinfo=timezone.utc), dates=[])
    item = SimpleNamespace(
        id=evidence_id, source_id="source-1", domain="nasa.gov", source_type="primary",
        publisher="NASA", kind="WEB", factcheck=None, title="Earth orbits the Sun",
        snippet="Earth follows an orbit around the Sun.", url="https://example.invalid/source",
        published_at=datetime(2026, 10, 24, tzinfo=timezone.utc), duplicate_of_id=None, is_demo=False,
    )
    demo_item = SimpleNamespace(**{**vars(item), "id": "demo-evidence", "source_id": "demo-source",
                                  "domain": "demo.invalid", "is_demo": True})
    run = SimpleNamespace(id="run-1", claim_id=claim_id, evidence=[item, demo_item])

    result = build_intelligence_snapshot(claim, run)

    assert result["persistence"] == "ON_DEMAND_READ_ONLY"
    assert result["evidence_ids_analyzed"] == [evidence_id]
    assert result["excluded_demo_evidence_ids"] == ["demo-evidence"]
    assert result["source_independence"]["raw_sources"] == 1
    assert result["source_independence"]["effective_sources"] == 1
    assert any(node["id"] == f"evidence:{evidence_id}" for node in result["evidence_graph"]["nodes"])
    assert result["timeline"]
