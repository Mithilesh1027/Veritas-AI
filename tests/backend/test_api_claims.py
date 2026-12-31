ARTICLE = {
    "headline": "Government launches Maharashtra rail project",
    "text": (
        "The government launched a ₹20,000 crore project in Maharashtra that will create 200,000 jobs in 2027. "
        "I think this is the best decision ever. Officials said that the first phase will open in March 2027.\n\n"
        "Will it be on time?"),
    "source_url": "https://example.com/story",
}


def test_claim_endpoint_returns_real_pipeline_output(client):
    r = client.post("/api/analyze/claim", json={"claim": "The government launched a ₹20,000 crore project in Maharashtra that will create 200,000 jobs in 2027."})
    assert r.status_code == 200
    b = r.json()
    assert b["mode"] == "CLAIM" and b["data_mode"] == "DEMO" and b["claim_count"] == 4
    assert b["ml_signal"]["label"] == "MODEL_NOT_CONFIGURED" and b["ml_signal"]["probability"] is None
    core = b["claims"][0]
    assert core["derivation"] == "CORE" and core["canonical"]["subject"] == "Government"
    assert b["claims"][1]["canonical"]["amount"] == "200000000000"


def test_article_endpoint_and_persistence(client):
    b = client.post("/api/analyze/article", json=ARTICLE).json()
    assert b["mode"] == "ARTICLE"
    texts = [c["text"] for c in b["claims"]]
    assert "The first phase will open in March 2027." in texts
    flags = {s["text"]: s["is_claim"] for s in b["sentences"]}
    assert flags["I think this is the best decision ever."] is False
    assert flags["Will it be on time?"] is False
    again = client.get(f"/api/analysis/{b['analysis_id']}").json()
    assert again["claims"] == b["claims"] and again["sentences"] == b["sentences"]
    one = client.get(f"/api/claims/{b['claims'][0]['claim_id']}").json()
    assert one["text"] == b["claims"][0]["text"]


def test_claims_listing_and_filter(client):
    client.post("/api/analyze/claim", json={"claim": "Inflation rose by 4 percent in 2026."})
    all_ = client.get("/api/claims").json()
    assert all_["total"] >= 1
    stat = client.get("/api/claims", params={"claim_type": "statistic"}).json()
    assert stat["items"] and all(c["claim_type"] == "STATISTIC" for c in stat["items"])


def test_no_claims_is_reported_not_faked(client):
    b = client.post("/api/analyze/article", json={"text": "What a lovely day. I love it!"}).json()
    assert b["claim_count"] == 0 and b["claims"] == []
    assert any("No checkable" in w for w in b["warnings"])


def test_validation_errors(client):
    assert client.post("/api/analyze/article", json={"text": "   "}).status_code == 422
    assert client.post("/api/analyze/claim", json={"claim": "hi"}).status_code == 422
    assert client.post("/api/analyze/article", json={"text": "x", "source_url": "javascript:alert(1)"}).status_code == 422
    assert client.post("/api/analyze/claim", json={}).status_code == 422


def test_very_long_article_is_rejected(client):
    r = client.post("/api/analyze/article", json={"text": "The board approved the plan. " * 3000})
    assert r.status_code == 413


def test_url_analysis_saves_the_fetched_article(monkeypatch, client):
    from app.api import analyze
    from app.services.article_fetch import FetchedArticle

    monkeypatch.setattr(
        analyze,
        "fetch_article",
        lambda _: FetchedArticle(
            title="Council approves projects",
            text="The municipal council approved four projects in Pune in 2025.",
            url="https://news.example/story",
        ),
    )
    r = client.post("/api/analyze/url", json={"url": "https://news.example/story"})
    assert r.status_code == 200
    assert r.json()["mode"] == "URL"
    assert r.json()["claim_count"] >= 1


def test_image_analysis_uses_local_ocr(monkeypatch, client):
    from app.api import analyze

    monkeypatch.setattr(
        analyze,
        "extract_text",
        lambda *_: "The municipal council approved four projects in Pune in 2025.",
    )
    r = client.post(
        "/api/analyze/image",
        files={"image": ("article.png", b"image bytes", "image/png")},
    )
    assert r.status_code == 200
    assert r.json()["mode"] == "IMAGE"
    assert r.json()["claim_count"] >= 1


def test_unknown_ids_404(client):
    assert client.get("/api/analysis/nope").status_code == 404
    assert client.get("/api/claims/nope").status_code == 404


def test_duplicate_article_reuses_article_row(client):
    a = client.post("/api/analyze/article", json=ARTICLE).json()
    b = client.post("/api/analyze/article", json=ARTICLE).json()
    assert a["analysis_id"] != b["analysis_id"]
    from sqlalchemy import func, select
    from app.db.session import SessionLocal
    from app.models import Article
    with SessionLocal() as db:
        n = db.scalar(select(func.count()).select_from(Article).where(Article.headline == ARTICLE["headline"]))
    assert n == 1


def test_simple_direct_claim_bypasses_article_threshold(client):
    b = client.post('/api/analyze/claim', json={'claim': 'The Earth orbits the Sun.'}).json()
    assert b['claim_count'] == 1
    assert b['claims'][0]['text'] == 'The Earth orbits the Sun.'
    assert b['claims'][0]['score_breakdown']['direct_claim'] is True

