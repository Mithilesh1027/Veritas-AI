def test_status_demo_mode_is_labelled(client):
    body = client.get("/api/system/status").json()
    assert body["data_mode"] == "DEMO"
    assert "NOT LIVE" in body["notice"]
    assert body["search_provider"] == "NOT_CONFIGURED"
    assert body["ml_classifier"] == "NOT_CONFIGURED"
    assert body["database"] == "AVAILABLE"
