# Phase 5: Evaluation and submission readiness

## Purpose

Phase 5 adds a repeatable offline evaluation suite for the evidence-analysis pipeline and records the limits that must accompany a project demonstration. It does not add external data, API dependencies, database writes, or model training.

## Offline stance benchmark

`tests/backend/test_phase5_evaluation.py` contains six hand-labeled synthetic premise/claim pairs: one SUPPORTS, one REFUTES, two NEUTRAL, and two IRRELEVANT. They are artificial test strings with reserved `.invalid` URLs; they are not real-world evidence or citations.

The test builds a four-class confusion matrix. Accuracy is calculated as diagonal cell count divided by all examples. Per-class precision is `TP/(TP+FP)`, recall is `TP/(TP+FN)`, F1 is `2*precision*recall/(precision+recall)`, and macro-F1 is the unweighted mean across the four labels. On this deliberately small conformance set the current implementation passes all six cases (accuracy 6/6; macro-F1 1.0). This checks the written rules against the cases; it is **not** an estimate of real-world fact-checking accuracy.

## Pipeline checks

The suite also checks that:

- multiple entries from the same publisher count as one source cluster, and balanced support/refutation produces a CONFLICTING result;
- a source exactly one half-life old gets temporal weight `2^(-age/H) = 0.5`;
- repeated evaluation at the same `as_of` time is deterministic;
- the Markdown report includes the used evidence ID and exact excerpt, and warns when the untrained lexical NLI backend is active.

## Run the evaluation

From the project root, with `TEST_DATABASE_URL` unset:

```powershell
Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
python -B -m pytest -p no:cacheprovider -q tests/backend/test_phase5_evaluation.py
```

The tests instantiate in-memory analysis components directly. They do not reset, migrate, or write to the application database.

## Limits to state during submission

- The active NLI fallback is a deterministic lexical heuristic, not a trained NLI model. Its outputs and the resulting posterior must not be described as calibrated truth probabilities.
- The active similarity fallback is TF-IDF cosine, not semantic embeddings; paraphrases may be missed.
- Live evidence starts with provider titles/snippets and available structured fact-check fields. An analyst can explicitly fetch and cache a selected public article; access restrictions, paywalls, and unsupported page layouts can prevent full-text extraction.
- Source-independence grouping cannot detect unrelated-looking reports that paraphrase the same uncited upstream source.
- The synthetic benchmark is intentionally small and does not test representative live-world accuracy. Tavily fact-check discovery supplies no structured ratings. Google Fact Check Tools can provide ratings when configured.

## Final demo check

1. Restart the backend from `backend` after code changes; keep the frontend available from `frontend`.
2. Open the Evidence page and refresh it. Confirm the assessment-limitations warning appears when the lexical fallback is active.
3. Download a fresh report. Check the verdict, used/excluded source IDs, excerpts, backend names, and warnings.
4. Present inconclusive output honestly; do not call the prototype a definitive true/fake detector.
