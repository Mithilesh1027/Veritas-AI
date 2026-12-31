from app.services.claim_detection.decomposer import decompose, parse_clause
from app.services.claim_detection.extractors import extract_attributes
from app.services.claim_detection.normalizer import canonicalize

SPEC = "The government launched a ₹20,000 crore project in Maharashtra that will create 200,000 jobs in 2027."


def test_spec_example_decomposes_into_independent_claims():
    d = decompose(SPEC)
    assert [(x.derivation, x.text) for x in d] == [
        ("CORE", "The government launched a project."),
        ("FACET", "The project is valued at ₹20,000 crore."),
        ("FACET", "The project is in Maharashtra."),
        ("CLAUSE", "The project will create 200,000 jobs in 2027."),
    ]


def test_no_invented_start_date():
    assert not any("begin" in x.text or "start" in x.text for x in decompose(SPEC))


def test_simple_sentence_is_kept_whole():
    d = decompose("The minister announced a new railway scheme.")
    assert len(d) == 1 and d[0].derivation == "SENTENCE"


def test_coordinated_clauses_share_subject_or_split():
    assert [x.text for x in decompose("Prices rose sharply and demand fell in Pune.")] == [
        "Prices rose sharply.", "Demand fell in Pune."]
    d = decompose("The board approved the plan and will fund it in 2027.")
    assert d[1].text == "The board will fund it in 2027."


def test_attribution_is_stripped_and_recorded():
    d = decompose("Officials said that the metro line will open in March 2027.")
    assert d[0].text == "The metro line will open in March 2027." and d[0].attribution == "Officials said"


def test_complement_is_not_treated_as_relative_clause():
    assert len(decompose("Officials said that the plan will cost Rs 5 crore.")) == 1


def test_unresolved_reference_is_flagged():
    d = decompose("Reports emerged, which will alarm markets.")
    flagged = [x for x in d if x.unresolved_reference]
    assert flagged and all(x.text.startswith("It ") for x in flagged)


def test_canonical_form_of_core_claims():
    t = "The project is valued at ₹20,000 crore."
    c = canonicalize(t, extract_attributes(t))
    assert c["parsed"] and c["subject"] == "Project" and c["amount"] == "200000000000" and c["currency"] == "INR"
    assert c["object"] is None
    t = "The project will create 200,000 jobs in 2027."
    c = canonicalize(t, extract_attributes(t))
    assert c["predicate"] == "will create" and c["object"] == "jobs"
    assert c["quantity"] == {"value": "200000", "unit": "jobs"} and c["date"] == "2027"


def test_unparseable_text_is_marked_not_guessed():
    t = "Railway budget 2027."
    c = canonicalize(t, extract_attributes(t))
    assert c["parsed"] is False and c["subject"] is None and c["predicate"] is None
    assert parse_clause("Nothing here") is None
