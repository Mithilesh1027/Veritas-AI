from datetime import datetime, timezone

import pytest

from app.services.nli import (
    Claim, Config, EvidenceAnalyzer, EvidenceItem, LexicalNLIBackend, LexicalTfidfBackend, Stance,
)


CLAIM = "The Earth orbits the Sun."


def analyze(text, *, evidence_id="source", demo=False, source="publisher.test", claim_review=None):
    analyzer = EvidenceAnalyzer(LexicalTfidfBackend(), LexicalNLIBackend(),
                                Config(relevance_threshold=0.15, default_temporal_sensitivity="static"))
    item = EvidenceItem(evidence_id=evidence_id, text=text, source_url=f"https://{source}/article",
                        source_name=source, source_type="news", is_demo=demo, claim_review=claim_review)
    return analyzer.analyze(Claim(claim_id="claim", text=CLAIM, temporal_sensitivity="static"),
                            [item], as_of=datetime(2026, 10, 25, tzinfo=timezone.utc))


def test_supporting_evidence_uses_selected_excerpt_and_model_formula_output():
    report = analyze("The Earth orbits the Sun, completing one revolution each year.")
    evidence = report.evidence[0]
    assert evidence.stance is Stance.SUPPORTS
    assert evidence.used is True
    assert evidence.excerpt and "Earth" in evidence.excerpt
    assert evidence.p_entail == 1.0


def test_contradicting_evidence_is_classified_as_refuting():
    report = analyze("The Earth does not orbit the Sun.")
    assert report.evidence[0].stance is Stance.REFUTES
    assert report.evidence[0].used is True


@pytest.mark.parametrize("text", [
    "Earth has one natural satellite called the Moon.",
    "A report about planets did not state whether Earth orbits the Sun.",
    "One example of a Sun-synchronous platform is NASA Aqua, which orbits above Earth's surface.",
    "Videos show the sun orbiting around Earth's North Pole.",
    "Why does Earth orbit the Sun?",
])
def test_neutral_or_question_only_evidence_is_not_presented_as_support(text):
    report = analyze(text)
    assert report.evidence[0].stance in {Stance.NEUTRAL, Stance.IRRELEVANT}
    assert report.evidence[0].stance is not Stance.SUPPORTS


def test_unrelated_evidence_is_irrelevant_and_excluded():
    evidence = analyze("Chocolate is made from cocoa beans.").evidence[0]
    assert evidence.stance is Stance.IRRELEVANT
    assert evidence.used is False


def test_fictional_demo_evidence_is_excluded_even_if_it_matches_the_claim():
    evidence = analyze(CLAIM, demo=True).evidence[0]
    assert evidence.stance is Stance.IRRELEVANT
    assert evidence.used is False
    assert "demo" in evidence.exclusion_reason.lower()
