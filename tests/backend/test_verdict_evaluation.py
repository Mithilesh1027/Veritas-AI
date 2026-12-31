"""Deterministic offline evaluation using synthetic claims and snippets only.

The strings below are test fixtures, not real-world evidence or citations.
"""
import pytest

from app.services.evidence.assessment import assess_claim, assess_source


SYNTHETIC_CLAIM = "The Riverdale bridge opened in June 2025."


@pytest.mark.parametrize(
    ("title", "snippet", "expected"),
    [
        (
            "Riverdale bridge opening confirmed",
            "The Riverdale bridge opened in June 2025.",
            "SUPPORTING",
        ),
        (
            "Riverdale transport update",
            "The Riverdale bridge did not open in June 2025.",
            "CONTRADICTING",
        ),
        (
            "Riverdale transport update",
            "The Riverdale bridge opening date remains unclear.",
            "INCONCLUSIVE",
        ),
        (
            "Riverdale bridge report",
            "The Riverdale bridge opening is confirmed, but false.",
            "INCONCLUSIVE",
        ),
        (
            "Riverdale bridge report",
            "The Riverdale bridge opened in June 2025. A separate parking permit claim was false.",
            "INCONCLUSIVE",
        ),
        (
            "Riverdale bridge report",
            "The Riverdale bridge opened in June 2025. A separate permit was confirmed.",
            "INCONCLUSIVE",
        ),
        (
            "Riverdale bridge report",
            "The Riverdale bridge did not close in June 2025.",
            "INCONCLUSIVE",
        ),
    ],
    ids=[
        "supporting", "contradicting", "no-clear-stance", "mixed-cues",
        "unrelated-contradiction", "unrelated-support", "unrelated-action",
    ],
)
def test_synthetic_source_assessment_matrix(title, snippet, expected):
    assert assess_source(SYNTHETIC_CLAIM, title=title, snippet=snippet) == expected


def test_synthetic_negated_stance_cues_remain_inconclusive():
    assert assess_source(
        SYNTHETIC_CLAIM,
        title="Riverdale bridge report",
        snippet="The Riverdale bridge opening is not confirmed.",
    ) == "INCONCLUSIVE"
    assert assess_source(
        SYNTHETIC_CLAIM,
        title="Riverdale bridge report",
        snippet="The Riverdale bridge claim is not false.",
    ) == "INCONCLUSIVE"


def test_synthetic_whats_false_section_does_not_refute_an_unrelated_claim():
    # Source-shaped regression fixture only: no live source text or citation is represented.
    earth_orbit_claim = "The Earth orbits the Sun."
    section_title = "Does Earth have a temporary second moon?"
    section_snippet = (
        "What's False\n\n"
        "However, a quasi-satellite is not a true moon, since it orbits the Sun rather than a planet."
    )

    assert assess_source(earth_orbit_claim, title=section_title, snippet=section_snippet) == "INCONCLUSIVE"


@pytest.mark.parametrize(
    "snippet",
    [
        "Earth orbits the Sun at an average distance of 149.60 million km.",
        "Earth revolves in orbit around the Sun in 365 days.",
    ],
    ids=["direct-orbit-statement", "revolves-in-orbit-statement"],
)
def test_synthetic_clear_earth_sun_orbit_relation_supports_claim(snippet):
    assert assess_source("The Earth orbits the Sun.", snippet=snippet) == "SUPPORTING"




def test_synthetic_question_only_cannot_establish_a_verdict():
    assert assess_source(
        "The Earth orbits the Sun.",
        title="Is saying that the Earth orbits around the Sun incorrect?",
        snippet="Is saying that the Earth orbits around the Sun incorrect?",
    ) == "INCONCLUSIVE"
    assert assess_source(
        "The Earth orbits the Sun.",
        snippet="Earth orbits the Sun?",
    ) == "INCONCLUSIVE"

def test_synthetic_qualified_barycenter_caveat_is_not_a_contradiction():
    assert assess_source(
        "The Earth orbits the Sun.",
        snippet="Earth does not actually orbit the Sun, but rather around the solar system's center of mass.",
    ) == "INCONCLUSIVE"


def test_synthetic_earth_claim_summary_keeps_direct_support_and_excludes_unrelated_contradiction():
    claim = "The Earth orbits the Sun."
    snippets = [
        ("synthetic NASA-shaped snippet", "Earth revolves in orbit around the Sun in 365 days."),
        ("synthetic encyclopedia-shaped snippet", "Earth orbits the Sun at an average distance of 149.60 million km."),
        (
            "Does Earth have a temporary second moon?",
            "What's False\n\nHowever, a quasi-satellite is not a true moon, since it orbits the Sun rather than a planet.",
        ),
    ]
    evidence = [
        {
            "evidence_id": f"synthetic-{index}",
            "title": title,
            "relationship": assess_source(claim, title=title, snippet=snippet),
        }
        for index, (title, snippet) in enumerate(snippets)
    ]

    result = assess_claim(evidence)
    assert result["verdict"] == "SUPPORTED"
    assert result["counts"] == {"supporting": 2, "contradicting": 0, "inconclusive": 1}


def test_synthetic_factcheck_ratings_require_a_very_close_match():
    exact_false = {"claim_reviewed": SYNTHETIC_CLAIM, "rating": "False"}
    changed_date_false = {
        "claim_reviewed": "The Riverdale bridge opened in May 2025.",
        "rating": "False",
    }
    unrelated_false = {"claim_reviewed": "A separate permit was false.", "rating": "False"}

    assert assess_source(SYNTHETIC_CLAIM, factcheck=exact_false) == "CONTRADICTING"
    assert assess_source(SYNTHETIC_CLAIM, factcheck=changed_date_false) == "INCONCLUSIVE"
    assert assess_source(SYNTHETIC_CLAIM, factcheck=unrelated_false) == "INCONCLUSIVE"


@pytest.mark.parametrize(
    ("evidence", "verdict", "counts"),
    [
        (
            [{"evidence_id": "s1", "title": "synthetic support", "relationship": "SUPPORTING"}],
            "SUPPORTED",
            {"supporting": 1, "contradicting": 0, "inconclusive": 0},
        ),
        (
            [{"evidence_id": "c1", "title": "synthetic contradiction", "relationship": "CONTRADICTING"}],
            "REFUTED",
            {"supporting": 0, "contradicting": 1, "inconclusive": 0},
        ),
        (
            [
                {"evidence_id": "s1", "title": "synthetic support", "relationship": "SUPPORTING"},
                {"evidence_id": "c1", "title": "synthetic contradiction", "relationship": "CONTRADICTING"},
            ],
            "CONFLICTING_EVIDENCE",
            {"supporting": 1, "contradicting": 1, "inconclusive": 0},
        ),
        (
            [
                {"evidence_id": "s1", "title": "synthetic source", "relationship": "SUPPORTING"},
                {"evidence_id": "s2", "title": "synthetic duplicate", "relationship": "SUPPORTING", "duplicate_status": "POSSIBLE_DUPLICATE"},
            ],
            "SUPPORTED",
            {"supporting": 1, "contradicting": 0, "inconclusive": 0},
        ),
        (
            [{"evidence_id": "d1", "title": "synthetic demo", "relationship": "SUPPORTING", "is_demo": True}],
            "NOT_ENOUGH_EVIDENCE",
            {"supporting": 0, "contradicting": 0, "inconclusive": 0},
        ),
    ],
    ids=["supported", "refuted", "mixed", "duplicate-excluded", "demo-excluded"],
)
def test_synthetic_claim_summary_matrix(evidence, verdict, counts):
    result = assess_claim(evidence)
    assert result["verdict"] == verdict
    assert result["counts"] == counts


def test_synthetic_inconclusive_evidence_does_not_outvote_a_clear_source():
    result = assess_claim([
        {"evidence_id": "s1", "title": "synthetic support", "relationship": "SUPPORTING"},
        {"evidence_id": "i1", "title": "synthetic inconclusive", "relationship": "INCONCLUSIVE"},
    ])
    assert result["verdict"] == "SUPPORTED"
    assert result["counts"] == {"supporting": 1, "contradicting": 0, "inconclusive": 1}

