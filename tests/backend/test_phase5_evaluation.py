from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.services.nli import Claim, Config, EvidenceAnalyzer, EvidenceItem, LexicalNLIBackend, LexicalTfidfBackend, Stance, Verdict


@dataclass(frozen=True)
class Case:
    claim: str
    snippet: str
    expected: Stance


# Hand-labeled, synthetic conformance examples; these are not live sources or citations.
CASES = [
    Case("The Riverdale bridge opened in June 2025.", "The Riverdale bridge opened in June 2025.", Stance.SUPPORTS),
    Case("The Riverdale bridge opened in June 2025.", "The Riverdale bridge did not open in June 2025.", Stance.REFUTES),
    Case("The Riverdale bridge opened in June 2025.", "Officials have not confirmed whether the Riverdale bridge opened in June 2025.", Stance.NEUTRAL),
    Case("The Riverdale bridge opened in June 2025.", "The Riverdale bridge is located downtown.", Stance.NEUTRAL),
    Case("The Riverdale bridge opened in June 2025.", "The city opened a public library.", Stance.IRRELEVANT),
    Case("The Riverdale bridge opened in June 2025.", "Did the Riverdale bridge open in June 2025?", Stance.IRRELEVANT),
]

AS_OF = datetime(2026, 10, 25, tzinfo=timezone.utc)


def _analyzer():
    return EvidenceAnalyzer(
        LexicalTfidfBackend(), LexicalNLIBackend(),
        Config(relevance_threshold=0.2, default_temporal_sensitivity="static"),
    )


def _run_case(index: int, case: Case):
    item = EvidenceItem(
        evidence_id=f"synthetic-{index}",
        text=case.snippet,
        source_url=f"https://synthetic-{index}.invalid/example",
        source_name=f"Synthetic Publisher {index}",
        source_type="test_fixture",
    )
    return _analyzer().analyze(
        Claim(claim_id=f"case-{index}", text=case.claim, temporal_sensitivity="static"),
        [item], as_of=AS_OF,
    ).evidence[0].stance


def _confusion_matrix(cases):
    labels = list(Stance)
    matrix = {actual.value: {pred.value: 0 for pred in labels} for actual in labels}
    for i, case in enumerate(cases):
        predicted = _run_case(i, case)
        matrix[case.expected.value][predicted.value] += 1
    return matrix


def test_phase5_offline_stance_benchmark_reports_confusion_matrix_and_metrics():
    matrix = _confusion_matrix(CASES)
    labels = [stance.value for stance in Stance]
    total = sum(sum(row.values()) for row in matrix.values())
    correct = sum(matrix[label][label] for label in labels)
    assert total == len(CASES)
    assert correct == total, matrix
    accuracy = correct / total
    per_class = {}
    for label in labels:
        tp = matrix[label][label]
        fp = sum(matrix[actual][label] for actual in labels if actual != label)
        fn = sum(matrix[label][pred] for pred in labels if pred != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = (precision, recall, f1)
    macro_f1 = sum(score[2] for score in per_class.values()) / len(per_class)
    assert accuracy == 1.0  # fixture conformance only; not real-world accuracy
    assert macro_f1 == 1.0
    assert matrix[Stance.SUPPORTS.value][Stance.SUPPORTS.value] == 1
    assert matrix[Stance.REFUTES.value][Stance.REFUTES.value] == 1
    assert matrix[Stance.NEUTRAL.value][Stance.NEUTRAL.value] == 2
    assert matrix[Stance.IRRELEVANT.value][Stance.IRRELEVANT.value] == 2


def test_phase5_source_aggregation_does_not_count_same_publisher_twice():
    analyzer = _analyzer()
    claim = Claim(claim_id="aggregate", text="The Riverdale bridge opened in June 2025.", temporal_sensitivity="static")
    items = [
        EvidenceItem("support-1", claim.text, "https://example.test/one", "Example Publisher", source_type="news"),
        EvidenceItem("support-2", claim.text, "https://example.test/two", "Example Publisher", source_type="news"),
        EvidenceItem("refute-1", "The Riverdale bridge did not open in June 2025.", "https://other.test/story", "Other Publisher", source_type="news"),
    ]
    report = analyzer.analyze(claim, items, as_of=AS_OF)
    assert len(report.clusters) == 2
    assert report.verdict.verdict is Verdict.CONFLICTING
    assert report.verdict.support_mass == 1.0
    assert report.verdict.refute_mass == 1.0


def test_phase5_temporal_half_life_is_auditable_and_deterministic():
    claim_date = AS_OF
    claim = Claim(claim_id="temporal", text="The Riverdale bridge opened in June 2025.",
                  reference_date=claim_date, temporal_sensitivity="fast", half_life_days=30)
    item = EvidenceItem("dated", claim.text, "https://publisher.test/story", "Publisher",
                        published_at=claim_date - timedelta(days=30), source_type="news")
    report = _analyzer().analyze(claim, [item], as_of=AS_OF)
    assert report.evidence[0].temporal.weight == 0.5
    assert "2^(-30.00/30)" in report.evidence[0].temporal.note
    assert report.to_json() == _analyzer().analyze(claim, [item], as_of=AS_OF).to_json()


def test_phase5_report_preserves_used_ids_excerpt_and_model_warning():
    case = CASES[0]
    analyzer = _analyzer()
    item = EvidenceItem("synthetic-support", case.snippet, "https://synthetic.invalid/source",
                        "Synthetic Publisher", source_type="test_fixture")
    report = analyzer.analyze(Claim(claim_id="report", text=case.claim, temporal_sensitivity="static"),
                              [item], as_of=AS_OF)
    markdown = report.to_markdown()
    assert "synthetic-support" in markdown
    assert case.snippet in markdown
    assert any("not a trained model" in warning for warning in report.warnings)
