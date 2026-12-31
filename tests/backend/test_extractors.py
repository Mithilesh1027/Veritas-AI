from app.services.claim_detection.extractors import extract_attributes, extract_dates, extract_numbers


def test_indian_amount_normalization():
    n = extract_numbers("a ₹20,000 crore project", [])
    assert n[0]["kind"] == "AMOUNT" and n[0]["currency"] == "INR" and n[0]["value"] == "200000000000"


def test_amount_variants():
    assert extract_numbers("Rs 5 lakh crore", [])[0]["value"] == "5000000000000"
    assert extract_numbers("$3.5 million", [])[0]["value"] == "3500000"
    assert extract_numbers("50 crore rupees", [])[0]["value"] == "500000000"


def test_percent_and_quantity_with_unit():
    nums = extract_numbers("up 12.5% and 200,000 jobs", [])
    kinds = {n["kind"]: n for n in nums}
    assert kinds["PERCENT"]["value"] == "12.5"
    assert kinds["QUANTITY"]["value"] == "200000" and kinds["QUANTITY"]["unit"] == "jobs"


def test_dates():
    d = {x["kind"]: x for x in extract_dates("On 15 January 2027 and in March 2026, by 2030, FY2026-27, yesterday")}
    assert d["FULL"]["iso"] == "2027-01-15"
    assert d["MONTH_YEAR"]["iso"] == "2026-03"
    assert d["YEAR"]["iso"] == "2030"
    assert d["FISCAL_YEAR"]["iso"] == "2026-27"
    assert d["RELATIVE"]["raw"] == "yesterday"


def test_bare_number_is_not_a_year():
    assert extract_dates("It created 2000 jobs.") == []


def test_number_inside_date_is_not_double_counted():
    a = extract_attributes("The event is on 15 January 2027.")
    assert a.numbers == []


def test_locations_use_gazetteer_only():
    a = extract_attributes("The line links Solapur and Nagpur in Maharashtra, India.")
    assert {l["text"] for l in a.locations} == {"Solapur", "Nagpur", "Maharashtra", "India"}
    assert extract_attributes("It reached Atlantis yesterday.").locations == []


def test_entities_person_org_acronym():
    a = extract_attributes("Railway Minister Ashwini Vaishnaw told the Ministry of Railways that RBI agreed.")
    got = {(e["text"], e["entity_type"]) for e in a.entities}
    assert ("Ashwini Vaishnaw", "PERSON") in got
    assert ("Ministry of Railways", "ORG") in got
    assert ("RBI", "ACRONYM") in got


def test_currency_and_fiscal_year_not_entities():
    a = extract_attributes("It will spend Rs 5 lakh crore in FY2026-27.")
    assert a.entities == []


def test_sentence_initial_common_word_is_not_entity():
    assert extract_attributes("Officials confirmed the plan.").entities == []
