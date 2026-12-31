def test_watchlist_is_persistent_and_validated(client):
    analyzed = client.post("/api/analyze/claim", json={
        "claim": "The observatory recorded a gamma ray burst on 3 March 2026.",
    })
    assert analyzed.status_code == 200
    claim_id = analyzed.json()["claims"][0]["claim_id"]

    added = client.post("/api/monitoring/watchlist", json={
        "claim_id": claim_id, "interval_minutes": 60,
    })
    assert added.status_code == 201
    entry = next(item for item in added.json()["items"] if item["claim_id"] == claim_id)
    assert entry["enabled"] is True and entry["interval_minutes"] == 60
    listed = client.get("/api/monitoring/watchlist")
    assert any(item["claim_id"] == claim_id for item in listed.json()["items"])

    invalid = client.post("/api/monitoring/watchlist", json={
        "claim_id": claim_id, "interval_minutes": 1,
    })
    assert invalid.status_code == 422
    removed = client.delete(f"/api/monitoring/watchlist/{claim_id}")
    assert removed.status_code == 204
    assert not any(item["claim_id"] == claim_id for item in client.get("/api/monitoring/watchlist").json()["items"])
