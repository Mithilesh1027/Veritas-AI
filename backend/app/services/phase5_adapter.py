"""Build an on-demand Phase 5 intelligence snapshot from saved Phase 1-4 data.

This adapter is deliberately read-only: it reconstructs the Phase 5 in-memory
service from one saved retrieval run and does not persist review state or alerts.
"""
from __future__ import annotations

from app.models import Claim as StoredClaim, RetrievalRun
from app.services.nli import Stance as AnalysisStance
from phase5 import Claim, Evidence, IntelligenceService, Source, Stance
from phase5.models import ensure_utc


def build_intelligence_snapshot(claim: StoredClaim, run: RetrievalRun) -> dict:
    from app.api.evidence import _phase4_report

    service = IntelligenceService()
    phase4 = {item.evidence_id: item
              for item in _phase4_report(run, claim.text, claim.dates).evidence}
    service.add_claim(Claim(id=claim.id, text=claim.text, created_at=ensure_utc(claim.created_at)))
    source_ids: dict[str, str] = {}
    analyzed_items = [item for item in run.evidence if not item.is_demo]
    excluded_demo_ids = [item.id for item in run.evidence if item.is_demo]
    for item in analyzed_items:
        # Unknown domains get unique IDs so unrelated sources are not collapsed.
        sid = item.source_id or (f"domain:{item.domain.lower()}" if item.domain else f"unknown:{item.id}")
        source_ids[item.id] = sid
        kind = (item.source_type or "unknown").lower()
        if kind not in {"primary", "secondary", "social"}:
            kind = "unknown"
        service.add_source(Source(id=sid, domain=item.domain or "",
                                 name=item.publisher or item.domain or "", kind=kind))

    stance_map = {AnalysisStance.SUPPORTS: Stance.SUPPORTS,
                  AnalysisStance.REFUTES: Stance.REFUTES}
    for item in analyzed_items:
        assessment = phase4.get(item.id)
        stance = stance_map.get(assessment.stance, Stance.NEUTRAL) if assessment else Stance.NEUTRAL
        text = item.article_text or " ".join(part for part in (item.title, item.snippet) if part).strip()
        service.add_evidence(Evidence(
            id=item.id, claim_id=claim.id, source_id=source_ids[item.id], text=text,
            stance=stance, published_at=ensure_utc(item.published_at), url=item.url or "",
            cites=(item.duplicate_of_id,) if item.duplicate_of_id else (),
        ))

    analysis = service.analyze(claim.id)
    independence = analysis.independence
    timeline = service.timeline.events(claim.id)
    return {
        "claim_id": claim.id,
        "retrieval_id": run.id,
        "persistence": "ON_DEMAND_READ_ONLY",
        "limitations": [
            "Analysis uses stored titles and snippets unless an analyst has fetched and cached that source's full text.",
            "Source ownership is unavailable in the existing database; independence groups use domain, duplicate, and citation links.",
            "Base reviewer signals are reconstructed per request; the application can synchronize them into persistent reviewer tasks. Generated alert state is stored separately.",
            "Opt-in background monitoring runs only while the backend process is online; the standalone reviewer HTTP server is not started by the application.",
        ],
        "evidence_graph": service.graph.to_dict(),
        "narrative": {"cluster_id": service.clusterer.cluster_of(claim.id),
                      "clusters": service.clusterer.clusters()},
        "source_independence": {
            "raw_sources": independence.raw_sources,
            "effective_sources": independence.effective_sources,
            "groups": [sorted(group) for group in independence.groups],
            "links": [{"source_a": a, "source_b": b, "reason": reason}
                      for a, b, reason in independence.links],
        },
        "copy_matches": [
            {"original_evidence_id": match.original_id, "copy_evidence_id": match.copy_id,
             "jaccard": match.jaccard, "containment": match.containment,
             "kind": match.kind, "direction_known": match.direction_known}
            for match in analysis.copies
        ],
        "conflicts": [
            {"kind": conflict.kind, "evidence_ids": list(conflict.evidence_ids),
             "severity": conflict.severity.name, "detail": conflict.detail}
            for conflict in analysis.conflicts
        ],
        "skeptic_review": {
            "outcome": analysis.skeptic.outcome,
            "objections": [{"code": objection.code, "severity": objection.severity.name,
                            "message": objection.message}
                           for objection in analysis.skeptic.objections],
        },
        "review_dashboard": service.dashboard.snapshot(),
        "timeline": [{"timestamp": event.ts.isoformat(), "kind": event.kind, "detail": event.detail}
                     for event in timeline],
        "evidence_ids_analyzed": [item.id for item in service.evidence.get(claim.id, [])],
        "excluded_demo_evidence_ids": excluded_demo_ids,
    }
