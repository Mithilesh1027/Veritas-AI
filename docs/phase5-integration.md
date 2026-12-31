# Phase 5: Advanced misinformation intelligence

## What is connected

The sidebar report, graph, source intelligence, history, narratives, monitoring, alerts, and analyst dashboard pages are now implemented. Settings and Responsible AI already had content and remain available.

The reviewed `misinfo_phase5.zip` package is included as `backend/phase5`. Demo fixtures are identified in the response and excluded from Phase 5 analysis. The Evidence page calls `GET /api/claims/{claim_id}/intelligence?run_id=...` to build a snapshot from a selected saved retrieval run. The snapshot includes:

- a claim/evidence/source graph with stance, publisher, duplicate, and citation edges;
- a narrative cluster for the claim;
- detected near-copy relationships and domain/copy/citation source groups;
- stance, number, and date conflict flags;
- rule-based skeptic objections, an ephemeral reviewer queue, and alert signals that can be saved through the Alerts page;
- a timeline reconstructed from claim creation and evidence publication times.

Phase 4 remains the source of per-item stances and claim-level verdict. Phase 5 does not change that verdict or report a new confidence score. Its copy/conflict/skeptic outputs are signals for review and must not be described as proof that a claim is true or false.

## Storage and operation

The intelligence snapshot is reconstructed from existing claim and retrieval rows. Human analyst decisions are persisted in `analyst_reviews` (migration `0004_analyst_reviews`). The analyst page can synchronize generated skeptic tasks into `analyst_queue_tasks` (migration `0008_persistent_review_queue`), assign them, and store reviewer resolutions. Proposed overrides remain advisory and do not change the automated verdict. The Alerts page can refresh deterministic alerts into `analyst_alerts` (migration `0005_analyst_alerts`), acknowledge open items, and retain resolved history by claim and retrieval run. Refreshing an alert snapshot does not change the automated verdict. Monitoring subscriptions are stored in `monitoring_watchlist` (migration `0007_persistent_monitoring`); adding a claim opts it into daily checks while the backend process is online. Checks are serialized in batches of ten, can also be triggered manually, and append ordinary retrieval runs. Removing a watch stops future checks. Selected evidence pages can be fetched through the guarded article reader and cached in the evidence record by migration `0006_evidence_article_text`. The archive's standalone HTTP server is not started by the application.

After updating the application, apply database migrations from the backend directory before starting the API:

```powershell
alembic upgrade head
```

The analyst dashboard can save and display review outcomes and notes, and the Alerts page can persist and acknowledge calculated alert signals for the selected evidence run. These records document human review and do not modify the automated Phase 4 verdict.

Restart the backend after code changes, then open an Evidence page with a saved retrieval run. The new **Phase 5 intelligence** panel reports source groups, possible copies, conflicts, skeptic review notes, and limitations.

## Limits

The archive is a deterministic heuristic package. Copy similarity is lexical; conflicts compare extracted text numbers/dates and existing Phase 4 stances. Source ownership data is not present in the current database. Linked page bodies are fetched only when an analyst requests them; unknown domains are kept separate rather than assumed independent. The report shows the evidence IDs involved in each finding. Human review remains necessary.

Human analyst decisions and refreshed alert history are persisted in the app database. The archive contains optional code to launch an unauthenticated local reviewer server; that standalone server is not wired into application startup or API routes. Scheduled monitoring uses the app's persistent opt-in watchlist instead of that archive worker.
