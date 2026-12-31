"""Aggregate intelligence views and persisted analyst review records."""
from datetime import datetime, timezone
import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import AnalystAlert, AnalystQueueTask, AnalystReview, Claim, RetrievalRun
from app.schemas.reviews import AnalystReviewCreate, QueueAssignment, QueueResolution
from app.core.config import get_settings
from app.services.llm_review import LLMReviewUnavailable, review_evidence
from app.services.phase5_adapter import build_intelligence_snapshot
from phase5 import NarrativeClusterer

router = APIRouter(prefix="/api/intelligence", tags=["intelligence"])


def _queue_task_dict(task: AnalystQueueTask) -> dict:
    return {"id": task.id, "claim_id": task.claim_id, "run_id": task.run_id,
            "fingerprint": task.fingerprint, "reasons": task.reasons,
            "priority": task.priority, "status": task.status,
            "assignee": task.assignee, "decision": task.decision,
            "new_verdict": task.new_verdict, "notes": task.notes,
            "created_at": task.created_at, "resolved_at": task.resolved_at}


@router.get("/claims/{claim_id}/review-queue")
def list_review_queue(claim_id: str, run_id: str, db: Session = Depends(get_db)):
    _claim_run(claim_id, run_id, db)
    rows = db.scalars(select(AnalystQueueTask).where(
        AnalystQueueTask.claim_id == claim_id, AnalystQueueTask.run_id == run_id,
    ).order_by(AnalystQueueTask.priority.desc(), AnalystQueueTask.created_at)).all()
    return {"claim_id": claim_id, "run_id": run_id,
            "items": [_queue_task_dict(task) for task in rows]}


@router.post("/claims/{claim_id}/review-queue/sync")
def sync_review_queue(claim_id: str, run_id: str, db: Session = Depends(get_db)):
    """Persist currently generated skeptic tasks; existing reviewer actions are preserved."""
    claim, run = _claim_run(claim_id, run_id, db)
    snapshot = build_intelligence_snapshot(claim, run)
    candidates = snapshot.get("review_dashboard", {}).get("pending", [])
    existing = db.scalars(select(AnalystQueueTask).where(
        AnalystQueueTask.claim_id == claim_id, AnalystQueueTask.run_id == run_id,
    )).all()
    by_fingerprint = {task.fingerprint: task for task in existing}
    for candidate in candidates:
        reasons = sorted(set(str(reason) for reason in candidate.get("reasons", [])))
        identity = json.dumps([claim_id, run_id, reasons], ensure_ascii=False, separators=(",", ":"))
        fingerprint = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        if fingerprint not in by_fingerprint:
            db.add(AnalystQueueTask(claim_id=claim_id, run_id=run_id, fingerprint=fingerprint,
                                    reasons=reasons, priority=int(candidate.get("priority", 50)),
                                    status="PENDING", notes=""))
    db.commit()
    return list_review_queue(claim_id, run_id, db)


@router.post("/claims/{claim_id}/review-queue/{task_id}/assign")
def assign_review_task(claim_id: str, task_id: str, run_id: str, payload: QueueAssignment,
                       db: Session = Depends(get_db)):
    _claim_run(claim_id, run_id, db)
    task = db.scalar(select(AnalystQueueTask).where(
        AnalystQueueTask.id == task_id, AnalystQueueTask.claim_id == claim_id,
        AnalystQueueTask.run_id == run_id,
    ))
    if not task:
        raise HTTPException(status_code=404, detail="Review queue task not found.")
    reviewer = payload.reviewer.strip()
    if not reviewer:
        raise HTTPException(status_code=422, detail="Reviewer name is required.")
    if task.status == "RESOLVED":
        raise HTTPException(status_code=409, detail="Review queue task is already resolved.")
    if task.status == "ASSIGNED" and task.assignee != reviewer:
        raise HTTPException(status_code=409, detail="Review queue task is assigned to another reviewer.")
    task.status, task.assignee = "ASSIGNED", reviewer
    db.commit()
    db.refresh(task)
    return _queue_task_dict(task)


@router.post("/claims/{claim_id}/review-queue/{task_id}/resolve")
def resolve_review_task(claim_id: str, task_id: str, run_id: str, payload: QueueResolution,
                        db: Session = Depends(get_db)):
    _claim_run(claim_id, run_id, db)
    reviewer = payload.reviewer.strip()
    if not reviewer:
        raise HTTPException(status_code=422, detail="Reviewer name is required.")
    task = db.scalar(select(AnalystQueueTask).where(
        AnalystQueueTask.id == task_id, AnalystQueueTask.claim_id == claim_id,
        AnalystQueueTask.run_id == run_id,
    ))
    if not task:
        raise HTTPException(status_code=404, detail="Review queue task not found.")
    if task.status == "RESOLVED":
        raise HTTPException(status_code=409, detail="Review queue task is already resolved.")
    if payload.decision == "override" and not payload.new_verdict:
        raise HTTPException(status_code=422, detail="An override must include the reviewer's proposed verdict.")
    if payload.decision != "override" and payload.new_verdict:
        raise HTTPException(status_code=422, detail="A proposed verdict is only valid for an override.")
    task.status, task.assignee, task.decision = "RESOLVED", reviewer, payload.decision
    task.notes, task.new_verdict = payload.notes, payload.new_verdict
    task.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return _queue_task_dict(task)


@router.post("/claims/{claim_id}/reviews/assist")
async def assist_review(claim_id: str, run_id: str, db: Session = Depends(get_db)):
    """Return advisory model notes from a local-only LLM without persisting or changing verdicts."""
    claim, run = _claim_run(claim_id, run_id, db)
    from app.api.evidence import retrieval_out

    report = retrieval_out(run, claim.text, claim.dates)
    included = [item for item in report.evidence if not item.is_demo][:12]
    payload = {
        "claim": claim.text,
        "deterministic_verdict": report.claim_assessment.verdict,
        "verdict_explanation": report.claim_assessment.explanation,
        "evidence": [{"evidence_id": item.evidence_id, "title": item.title,
                      "source": item.publisher or item.domain, "url": item.url,
                      "assessment": item.nli_label, "excerpt": (item.snippet or "")[:1800]}
                     for item in included],
    }
    try:
        result = await review_evidence(get_settings(), payload)
        allowed_ids = {item["evidence_id"] for item in payload["evidence"]}
        result["evidence_notes"] = [item for item in result["evidence_notes"] if item["evidence_id"] in allowed_ids]
        return result
    except LLMReviewUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _review_dict(review: AnalystReview) -> dict:
    return {"id": review.id, "claim_id": review.claim_id, "run_id": review.run_id,
            "outcome": review.outcome, "note": review.note, "reviewer": review.reviewer,
            "created_at": review.created_at}


@router.get("/claims/{claim_id}/reviews")
def list_reviews(claim_id: str, run_id: str, db: Session = Depends(get_db)):
    claim = db.get(Claim, claim_id)
    run = db.get(RetrievalRun, run_id)
    if not claim or not run or run.claim_id != claim_id:
        raise HTTPException(status_code=404, detail="Saved claim or retrieval run not found.")
    reviews = db.scalars(select(AnalystReview).where(
        AnalystReview.claim_id == claim_id, AnalystReview.run_id == run_id,
    ).order_by(AnalystReview.created_at.desc())).all()
    return {"claim_id": claim_id, "run_id": run_id,
            "items": [_review_dict(review) for review in reviews]}


@router.post("/claims/{claim_id}/reviews", status_code=201)
def create_review(claim_id: str, run_id: str, payload: AnalystReviewCreate,
                  db: Session = Depends(get_db)):
    claim = db.get(Claim, claim_id)
    run = db.get(RetrievalRun, run_id)
    if not claim or not run or run.claim_id != claim_id:
        raise HTTPException(status_code=404, detail="Saved claim or retrieval run not found.")
    review = AnalystReview(claim_id=claim_id, run_id=run_id,
                           reviewer=payload.reviewer.strip() or "Local analyst",
                           outcome=payload.outcome, note=payload.note.strip() if payload.note else None,
                           created_at=datetime.now(timezone.utc))
    db.add(review)
    db.commit()
    db.refresh(review)
    return _review_dict(review)


def _alert_dict(alert: AnalystAlert) -> dict:
    return {"id": alert.id, "claim_id": alert.claim_id, "run_id": alert.run_id,
            "fingerprint": alert.fingerprint, "kind": alert.kind, "severity": alert.severity,
            "message": alert.message, "evidence_ids": alert.evidence_ids, "state": alert.state,
            "first_seen_at": alert.first_seen_at, "last_seen_at": alert.last_seen_at}


def _claim_run(claim_id: str, run_id: str, db: Session) -> tuple[Claim, RetrievalRun]:
    claim = db.get(Claim, claim_id)
    run = db.get(RetrievalRun, run_id)
    if not claim or not run or run.claim_id != claim_id:
        raise HTTPException(status_code=404, detail="Saved claim or retrieval run not found.")
    return claim, run


@router.get("/claims/{claim_id}/alerts")
def list_alerts(claim_id: str, run_id: str, db: Session = Depends(get_db)):
    _claim_run(claim_id, run_id, db)
    rows = db.scalars(select(AnalystAlert).where(
        AnalystAlert.claim_id == claim_id, AnalystAlert.run_id == run_id,
    ).order_by(AnalystAlert.last_seen_at.desc())).all()
    return {"claim_id": claim_id, "run_id": run_id,
            "items": [_alert_dict(alert) for alert in rows]}


@router.post("/claims/{claim_id}/alerts/refresh")
def refresh_alerts(claim_id: str, run_id: str, db: Session = Depends(get_db)):
    """Recalculate deterministic signals and persist their current alert state."""
    claim, run = _claim_run(claim_id, run_id, db)
    snapshot = build_intelligence_snapshot(claim, run)
    candidates: list[dict] = []
    for alert in snapshot.get("review_dashboard", {}).get("alerts", {}).get("open", []):
        candidates.append({"kind": str(alert.get("kind", "REVIEW")),
                          "severity": str(alert.get("severity", "INFO")),
                          "message": str(alert.get("message", "Review signal")),
                          "evidence_ids": sorted(str(x) for x in alert.get("evidence_ids", []))})
    for conflict in snapshot.get("conflicts", []):
        candidates.append({"kind": f"{conflict.get('kind', 'EVIDENCE')}_CONFLICT",
                           "severity": str(conflict.get("severity", "INFO")),
                           "message": str(conflict.get("detail", "Evidence conflict")),
                           "evidence_ids": sorted(str(x) for x in conflict.get("evidence_ids", []))})
    now = datetime.now(timezone.utc)
    active: dict[str, dict] = {}
    for candidate in candidates:
        identity = json.dumps([candidate["kind"], candidate["message"], candidate["evidence_ids"]],
                              ensure_ascii=False, separators=(",", ":"))
        fingerprint = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        active[fingerprint] = {**candidate, "fingerprint": fingerprint}
    existing_rows = db.scalars(select(AnalystAlert).where(
        AnalystAlert.claim_id == claim_id, AnalystAlert.run_id == run_id,
    )).all()
    existing = {row.fingerprint: row for row in existing_rows}
    for fingerprint, candidate in active.items():
        row = existing.get(fingerprint)
        if row:
            row.kind = candidate["kind"]
            row.severity = candidate["severity"]
            row.message = candidate["message"]
            row.evidence_ids = candidate["evidence_ids"]
            row.last_seen_at = now
            if row.state == "RESOLVED":
                row.state = "OPEN"
        else:
            db.add(AnalystAlert(claim_id=claim_id, run_id=run_id,
                                fingerprint=fingerprint, kind=candidate["kind"],
                                severity=candidate["severity"], message=candidate["message"],
                                evidence_ids=candidate["evidence_ids"], state="OPEN",
                                first_seen_at=now, last_seen_at=now))
    for fingerprint, row in existing.items():
        if fingerprint not in active and row.state != "RESOLVED":
            row.state = "RESOLVED"
    db.commit()
    rows = db.scalars(select(AnalystAlert).where(
        AnalystAlert.claim_id == claim_id, AnalystAlert.run_id == run_id,
    ).order_by(AnalystAlert.last_seen_at.desc())).all()
    return {"claim_id": claim_id, "run_id": run_id,
            "items": [_alert_dict(alert) for alert in rows]}


@router.post("/claims/{claim_id}/alerts/{alert_id}/acknowledge")
def acknowledge_alert(claim_id: str, alert_id: str, run_id: str, db: Session = Depends(get_db)):
    _claim_run(claim_id, run_id, db)
    alert = db.scalar(select(AnalystAlert).where(
        AnalystAlert.id == alert_id, AnalystAlert.claim_id == claim_id, AnalystAlert.run_id == run_id,
    ))
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    if alert.state == "OPEN":
        alert.state = "ACKNOWLEDGED"
        db.commit()
        db.refresh(alert)
    return _alert_dict(alert)


@router.get("/narratives")
def narratives(limit: int = 200, db: Session = Depends(get_db)):
    """Group saved claims using the package's documented bag-of-words cosine rule."""
    limit = max(1, min(limit, 500))
    newest = db.scalars(select(Claim).order_by(Claim.created_at.desc(), Claim.ordinal.desc()).limit(limit)).all()
    claims = list(reversed(newest))
    clusterer = NarrativeClusterer(threshold=0.35)
    by_id = {}
    for claim in claims:
        clusterer.add(claim.id, claim.text)
        by_id[claim.id] = claim
    clusters = []
    for cluster_id, claim_ids in clusterer.clusters().items():
        clusters.append({
            "cluster_id": cluster_id, "label": clusterer.label(cluster_id),
            "size": len(claim_ids),
            "claims": [{"claim_id": cid, "text": by_id[cid].text,
                        "created_at": by_id[cid].created_at} for cid in claim_ids],
        })
    return {
        "claim_count": len(claims), "algorithm": "Bag-of-words cosine; cluster threshold 0.35.",
        "limitations": ["This lexical grouping can miss paraphrases and can group claims that share common words.",
                        "Clusters are rebuilt from saved claims on each request and are not persisted."],
        "clusters": sorted(clusters, key=lambda item: (-item["size"], item["cluster_id"])),
    }
