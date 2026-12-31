from app.services.claim_detection.detector import CHECKABILITY_THRESHOLD, checkability, classify_claim
from app.services.claim_detection.extractors import extract_attributes


def score(t):
    return checkability(t, extract_attributes(t))["score"]


def test_factual_sentence_is_checkable():
    assert score("The government launched a ₹20,000 crore project in Maharashtra.") >= CHECKABILITY_THRESHOLD


def test_opinion_question_and_first_person_are_not_claims():
    assert score("This is the best railway project ever built in India.") < CHECKABILITY_THRESHOLD
    assert score("Will the government launch the project in Maharashtra?") < CHECKABILITY_THRESHOLD
    assert score("I think the government should build more railways.") < CHECKABILITY_THRESHOLD


def test_score_is_explained_by_signals():
    r = checkability("The minister announced a new scheme in Delhi.", extract_attributes("The minister announced a new scheme in Delhi."))
    assert round(sum(s["weight"] for s in r["signals"]), 2) == r["score"]
    assert r["signals"][0]["name"] == "base"


def test_claim_types():
    def t(x): return classify_claim(x, extract_attributes(x))[0]
    assert t("The vaccine reduced hospital admissions.") == "HEALTH"
    assert t("Inflation rose by 4 percent in 2026.") == "STATISTIC"
    assert t("The scheme offers free electricity.") == "POLICY"
    assert t("Nothing to see here.") == "OTHER"


def test_orbit_is_recognized_as_a_factual_verb():
    assert score('The Earth orbits the Sun.') >= CHECKABILITY_THRESHOLD

