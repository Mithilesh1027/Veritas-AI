def _claim_and_run(client):
    response = client.post("/api/analyze/claim", json={
        "claim": "The government will provide free electricity to every household from January 2027.",
    })
    assert response.status_code == 200
    claim_id = response.json()["claims"][0]["claim_id"]
    retrieval = client.post(f"/api/claims/{claim_id}/retrieve")
    assert retrieval.status_code == 200
    return claim_id, retrieval.json()["retrieval_id"]


def test_analyst_review_is_saved_for_the_selected_run(client):
    claim_id, run_id = _claim_and_run(client)
    path = f"/api/intelligence/claims/{claim_id}/reviews"
    created = client.post(path, params={"run_id": run_id}, json={
        "outcome": "NEEDS_MORE_EVIDENCE", "note": "Compare the cited source against the official policy.",
    })
    assert created.status_code == 201
    record = created.json()
    assert record["claim_id"] == claim_id and record["run_id"] == run_id
    assert record["outcome"] == "NEEDS_MORE_EVIDENCE"

    listed = client.get(path, params={"run_id": run_id})
    assert listed.status_code == 200
    assert listed.json()["items"] == [record]
    assert client.get(path, params={"run_id": "missing"}).status_code == 404


def test_alert_refresh_is_repeatable_and_alert_state_persists(client):
    claim_id, run_id = _claim_and_run(client)
    path = f"/api/intelligence/claims/{claim_id}/alerts"
    refreshed = client.post(f"{path}/refresh", params={"run_id": run_id})
    assert refreshed.status_code == 200
    first = refreshed.json()["items"]

    refreshed_again = client.post(f"{path}/refresh", params={"run_id": run_id})
    assert refreshed_again.status_code == 200
    second = refreshed_again.json()["items"]
    assert [item["id"] for item in second] == [item["id"] for item in first]

    if first:
        alert = first[0]
        acknowledged = client.post(
            f"{path}/{alert['id']}/acknowledge", params={"run_id": run_id}, json={},
        )
        assert acknowledged.status_code == 200
        assert acknowledged.json()["state"] == "ACKNOWLEDGED"
        listed = client.get(path, params={"run_id": run_id}).json()
        saved = next(item for item in listed["items"] if item["id"] == alert["id"])
        assert saved["state"] == "ACKNOWLEDGED"


def test_reviewer_queue_sync_assign_and_resolve_are_persisted(client):
    import hashlib
    import json
    from app.db.session import SessionLocal
    from app.models import AnalystQueueTask

    claim_id, run_id = _claim_and_run(client)
    base = f"/api/intelligence/claims/{claim_id}/review-queue"
    synced = client.post(f"{base}/sync", params={"run_id": run_id})
    assert synced.status_code == 200
    synced_again = client.post(f"{base}/sync", params={"run_id": run_id})
    assert synced_again.status_code == 200
    assert [item["id"] for item in synced_again.json()["items"]] == [
        item["id"] for item in synced.json()["items"]]

    # Seed a deterministic task so the assignment and resolution paths are covered
    # even when the demo evidence raises no skeptic queue item.
    reasons = ["test: manual review requested"]
    fingerprint = hashlib.sha256(json.dumps(
        [claim_id, run_id, reasons], ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()
    with SessionLocal() as db:
        task = db.query(AnalystQueueTask).filter_by(run_id=run_id, fingerprint=fingerprint).first()
        if task is None:
            db.add(AnalystQueueTask(claim_id=claim_id, run_id=run_id, fingerprint=fingerprint,
                                    reasons=reasons, priority=75, status="PENDING", notes=""))
            db.commit()
            task = db.query(AnalystQueueTask).filter_by(run_id=run_id, fingerprint=fingerprint).one()

    listed = client.get(base, params={"run_id": run_id})
    assert listed.status_code == 200
    task_data = next(item for item in listed.json()["items"] if item["fingerprint"] == fingerprint)
    task_id = task_data["id"]
    assigned = client.post(f"{base}/{task_id}/assign", params={"run_id": run_id},
                           json={"reviewer": "Analyst A"})
    assert assigned.status_code == 200
    assert assigned.json()["status"] == "ASSIGNED"

    invalid_override = client.post(f"{base}/{task_id}/resolve", params={"run_id": run_id},
                                   json={"reviewer": "Analyst A", "decision": "override"})
    assert invalid_override.status_code == 422
    resolved = client.post(f"{base}/{task_id}/resolve", params={"run_id": run_id}, json={
        "reviewer": "Analyst A", "decision": "override", "new_verdict": "INCONCLUSIVE",
        "notes": "A human proposal, kept separate from the automated assessment.",
    })
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "RESOLVED"
    assert resolved.json()["new_verdict"] == "INCONCLUSIVE"
    assert client.get(base, params={"run_id": run_id}).json()["items"]
