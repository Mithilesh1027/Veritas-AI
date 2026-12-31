from app.services.evidence.queries import ClaimInput, factcheck_query, generate_queries, keywords


def claim(text="The government will provide free electricity to every household from January 2027.", **kw):
    base = dict(text=text, claim_type="POLICY", canonical={"subject": "Government", "object": "free electricity to every household"},
                entities=[], locations=[], dates=[{"raw": "January 2027", "kind": "MONTH_YEAR", "iso": "2027-01"}], numbers=[])
    base.update(kw)
    return ClaimInput(**base)


def test_support_and_skeptic_queries_are_both_generated():
    qs = generate_queries(claim())
    modes = [q.mode for q in qs]
    assert "SUPPORT" in modes and modes.count("SKEPTIC") >= 2
    assert any("false" in q.text for q in qs) and any("fact check" in q.text for q in qs)
    assert [q.id for q in qs] == [f"q{i}" for i in range(1, len(qs) + 1)]


def test_keywords_prefer_entities_and_drop_stopwords():
    c = claim(entities=[{"text": "Ministry of Railways", "entity_type": "ORG"}], locations=[{"text": "Maharashtra", "kind": "STATE"}])
    kw = keywords(c)
    assert kw.startswith("Ministry of Railways Maharashtra")
    assert " will " not in f" {kw} " and len(kw.split()) <= 12


def test_queries_are_unique_capped_and_non_empty():
    qs = generate_queries(claim(), max_queries=3)
    assert len(qs) == 3 and len({q.text.lower() for q in qs}) == 3 and all(q.text.strip() for q in qs)


def test_official_query_only_for_indian_government_topics():
    india = claim(locations=[{"text": "Maharashtra", "kind": "STATE"}])
    assert any(q.mode == "OFFICIAL" and q.domain == "gov.in" for q in generate_queries(india))
    assert not any(q.mode == "OFFICIAL" for q in generate_queries(claim()))
    sports = claim("Mumbai won the match.", claim_type="SPORTS", locations=[{"text": "Mumbai", "kind": "CITY"}])
    assert not any(q.mode == "OFFICIAL" for q in generate_queries(sports))


def test_long_claim_text_is_trimmed():
    q = generate_queries(claim("word " * 200))[0]
    assert len(q.text.split()) <= 40 and len(q.text) <= 300


def test_factcheck_query_is_separate():
    fq = factcheck_query(claim())
    assert fq.mode == "FACT_CHECK" and fq.method == "factcheck"
