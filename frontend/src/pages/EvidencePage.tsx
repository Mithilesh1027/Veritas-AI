import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "../services/api";
import { DemoBanner } from "../components/DemoBanner";
import { EvidenceCard } from "../components/EvidenceCard";
import type { LlmReviewOut, RetrievalOut, Verdict } from "../types/api";
import { safeHttpUrl } from "../utils/format";

const assessmentLabel: Record<Verdict, string> = {
  SUPPORTED: "Supported by retrieved evidence",
  REFUTED: "Refuted by retrieved evidence",
  NOT_ENOUGH_EVIDENCE: "Not enough evidence",
  CONFLICTING_EVIDENCE: "Sources disagree",
  POTENTIALLY_MISLEADING: "Potentially misleading",
};
const assessmentTone: Record<Verdict, string> = {
  SUPPORTED: "border-verdict-supported",
  REFUTED: "border-verdict-refuted",
  NOT_ENOUGH_EVIDENCE: "border-verdict-insufficient",
  CONFLICTING_EVIDENCE: "border-verdict-conflicting",
  POTENTIALLY_MISLEADING: "border-verdict-conflicting",
};

function Queries({ r }: { r: RetrievalOut }) {
  return (
    <details className="mt-4">
      <summary className="cursor-pointer text-sm text-signal">How this was searched ({r.queries.length} searches + fact-check database)</summary>
      <ul className="mt-2 space-y-1 text-sm">
        {r.queries.map((q) => (
          <li key={q.id}>
            <span className="text-muted">{q.mode.toLowerCase()} · {q.method}{q.domain ? ` · ${q.domain}` : ""}: </span>
            <code className="break-words">{q.text}</code>{" "}
            {q.status === "OK" && <span className="text-muted">({q.result_count} results)</span>}
            {q.status !== "OK" && <span className="text-verdict-refuted">({q.status.toLowerCase()}{q.error_message ? `: ${q.error_message}` : ""})</span>}
          </li>
        ))}
        <li>
          <span className="text-muted">fact-check database ({r.factcheck_provider}): </span>
          {r.factcheck.status === "OK" ? `${r.factcheck.result_count} results` : <span className="text-verdict-refuted">{r.factcheck.message}</span>}
        </li>
      </ul>
    </details>
  );
}

export default function EvidencePage() {
  const { claimId = "" } = useParams();
  const qc = useQueryClient();
  const key = ["claim-evidence", claimId];
  const { data, isLoading, error } = useQuery({ queryKey: key, queryFn: () => api.claimEvidence(claimId), retry: false });
  const intelligence = useQuery({
    queryKey: ["claim-intelligence", claimId, data?.retrieval?.retrieval_id],
    queryFn: () => api.claimIntelligence(claimId, data!.retrieval!.retrieval_id),
    enabled: Boolean(data?.retrieval), retry: false,
  });
  const run = useMutation({
    mutationFn: () => api.retrieveEvidence(claimId),
    onSuccess: (r) => qc.setQueryData(key, { claim_id: r.claim_id, claim_text: r.claim_text, run_count: (data?.run_count ?? 0) + 1, retrieval: r }),
  });
  const llmReview = useMutation({
    mutationFn: () => api.assistAnalystReview(claimId, data!.retrieval!.retrieval_id),
  });

  if (isLoading) return <p className="text-muted">Loading…</p>;
  if (error || !data) return <p role="alert" className="text-verdict-refuted">{error?.message ?? "Claim not found."}</p>;
  const r = data.retrieval;
  const factChecks = r?.evidence.filter((e) => e.kind === "FACT_CHECK") ?? [];
  const others = r?.evidence.filter((e) => e.kind !== "FACT_CHECK") ?? [];

  return (
    <div className="max-w-3xl">
      <h1 className="text-3xl font-medium">Evidence</h1>
      <p className="mt-3 font-serif text-xl leading-snug">{data.claim_text}</p>
      <div className="mt-4 flex items-center gap-3">
        <button onClick={() => run.mutate()} disabled={run.isPending}
          className="rounded-sm bg-signal px-4 py-2 text-sm font-medium text-paper disabled:opacity-40">
          {run.isPending ? "Checking evidence…" : r ? "Recheck with new evidence" : "Check this claim against evidence"}
        </button>
        {r && <span className="text-xs text-muted">{data.run_count} search run{data.run_count === 1 ? "" : "s"} saved for this claim</span>}
      </div>
      {run.isError && <p role="alert" className="mt-3 text-sm text-verdict-refuted">{run.error.message}</p>}

      {!r && !run.isPending && (
        <p className="mt-6 text-sm text-muted">No evidence search has been run for this claim yet.</p>
      )}

      {r && (
        <div className="mt-6 space-y-4">
          {r.data_mode === "DEMO" && <DemoBanner />}
          {r.status === "FAILED" && (
            <div role="alert" className="border border-verdict-refuted px-4 py-3 text-sm">
              <strong className="text-verdict-refuted">Evidence retrieval failed.</strong>
              <ul className="mt-1 list-disc pl-5">{r.notices.map((n) => <li key={n}>{n}</li>)}</ul>
              <p className="mt-1 text-muted">No results are shown because none were retrieved. Nothing has been substituted.</p>
            </div>
          )}
          {r.status === "PARTIAL" && (
            <div role="status" className="border border-verdict-insufficient px-4 py-3 text-sm">
              <strong className="text-verdict-insufficient">Incomplete retrieval.</strong>
              <ul className="mt-1 list-disc pl-5">{r.notices.filter((n) => !n.startsWith("DEMO")).map((n) => <li key={n}>{n}</li>)}</ul>
            </div>
          )}
          <p className="text-sm text-muted">
            {r.counts.total} result{r.counts.total === 1 ? "" : "s"} · {r.counts.unique} unique · {r.counts.possible_duplicates} possible duplicate{r.counts.possible_duplicates === 1 ? "" : "s"} ·{" "}
            {r.counts.fact_checks} fact-check{r.counts.fact_checks === 1 ? "" : "s"} · {r.counts.with_date} with a date · {r.search_provider} · {r.duration_ms} ms
          </p>
          <section aria-label="Claim check result" className={`border-l-4 ${assessmentTone[r.claim_assessment.verdict]} bg-panel p-4`}>
            <h2 className="text-2xl font-medium">Claim check result: {assessmentLabel[r.claim_assessment.verdict]}</h2>
            <p className="mt-1 text-xs text-muted">Result for this claim, based on the retrieved sources below.</p>
            <p className="mt-2 text-sm">{r.claim_assessment.explanation}</p>
            <p className="mt-2 text-xs text-muted">
              {r.claim_assessment.counts.supporting} supporting · {r.claim_assessment.counts.contradicting} contradicting · {r.claim_assessment.counts.inconclusive} inconclusive
            </p>
            {r.claim_assessment.aggregation && <p className="mt-1 text-xs text-muted">
              {r.claim_assessment.aggregation.independent_clusters_used} independent source groups · support mass {r.claim_assessment.aggregation.support_mass.toFixed(3)} · refute mass {r.claim_assessment.aggregation.refute_mass.toFixed(3)}
            </p>}
            {!!r.claim_assessment.aggregation?.warnings?.length && <aside role="note" className="mt-3 border border-verdict-insufficient px-3 py-2 text-xs">
              <strong className="text-verdict-insufficient">Assessment limitations</strong>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {r.claim_assessment.aggregation.warnings.slice(0, 4).map((warning) => <li key={warning}>{warning}</li>)}
              </ul>
              {r.claim_assessment.aggregation.warnings.length > 4 && <p className="mt-1">See the full report for remaining warnings.</p>}
            </aside>}
            <a className="mt-2 inline-block text-sm text-signal underline"
              href={`/api/claims/${encodeURIComponent(r.claim_id)}/verification-report.md?run_id=${encodeURIComponent(r.retrieval_id)}`}>
              Download full evidence report
            </a>
            <div className="mt-4 border-t border-rule pt-3">
              <button onClick={() => llmReview.mutate()} disabled={llmReview.isPending}
                className="rounded-sm border border-signal px-3 py-2 text-sm text-signal disabled:opacity-40">
                {llmReview.isPending ? "Reviewing locally…" : "Ask local AI to review evidence"}
              </button>
              {llmReview.isError && <p role="status" className="mt-2 text-sm text-muted">{llmReview.error.message}</p>}
              {llmReview.data && <LocalReview review={llmReview.data} />}
            </div>
            {r.claim_assessment.evidence_links.length > 0 && (
              <ul className="mt-2 space-y-1 text-sm">
                {r.claim_assessment.evidence_links.map((item) => (
                  <li key={item.evidence_id}>
                    {safeHttpUrl(item.url) ? <a className="text-signal underline" href={safeHttpUrl(item.url)!} target="_blank" rel="noopener noreferrer">{item.title}</a> : item.title}
                    <span className="text-muted"> — {item.relationship.toLowerCase()}
                      {typeof item.used_in_verdict === "boolean" && (item.used_in_verdict
                        ? ` · used (${item.source_group}, weight ${item.assessment_weight?.toFixed(3)})`
                        : ` · not used: ${item.use_reason}`)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          {intelligence.data && (
            <section aria-label="Phase 5 intelligence" className="border border-rule bg-panel p-4">
              <h2 className="text-xl font-medium">Phase 5 intelligence</h2>
              <p className="mt-2 text-sm text-muted">Read-only analysis of the saved evidence for this search run.</p>
              <p className="mt-2 text-sm">
                {intelligence.data.source_independence.effective_sources} independent source group{intelligence.data.source_independence.effective_sources === 1 ? "" : "s"} from {intelligence.data.source_independence.raw_sources} source{intelligence.data.source_independence.raw_sources === 1 ? "" : "s"}
                · {intelligence.data.copy_matches.length} possible copied item{intelligence.data.copy_matches.length === 1 ? "" : "s"}
                · {intelligence.data.conflicts.length} conflict{intelligence.data.conflicts.length === 1 ? "" : "s"}
              </p>
              <p className="mt-1 text-sm">Skeptic review: <strong>{intelligence.data.skeptic_review.outcome.replace("_", " ")}</strong>
                · {intelligence.data.skeptic_review.objections.length} review note{intelligence.data.skeptic_review.objections.length === 1 ? "" : "s"}
                · {intelligence.data.timeline.length} timeline event{intelligence.data.timeline.length === 1 ? "" : "s"}
              </p>
              {!!intelligence.data.conflicts.length && <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
                {intelligence.data.conflicts.map((conflict, i) => <li key={`${conflict.kind}-${i}`}>
                  {conflict.severity} {conflict.kind} conflict involving evidence {conflict.evidence_ids.join(", ")}: {conflict.detail}
                </li>)}
              </ul>}
              {!!intelligence.data.skeptic_review.objections.length && <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
                {intelligence.data.skeptic_review.objections.map((objection) => <li key={objection.code}>
                  {objection.severity}: {objection.message}
                </li>)}
              </ul>}
              <details className="mt-3 text-xs text-muted">
                <summary className="cursor-pointer text-signal">Phase 5 limitations</summary>
                <ul className="mt-2 list-disc space-y-1 pl-5">
                  {intelligence.data.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}
                </ul>
              </details>
            </section>
          )}
          {intelligence.isError && <p role="status" className="text-xs text-muted">Phase 5 intelligence is currently unavailable.</p>}
          <Queries r={r} />

          {r.status !== "FAILED" && r.evidence.length === 0 && (
            <p className="text-sm">No results were found for this claim{r.data_mode === "DEMO" ? ". Demo mode only contains a handful of fictional example documents" : ""}.</p>
          )}
          {factChecks.length > 0 && (
            <section aria-label="Fact-checks">
              <h2 className="mb-2 text-xl font-medium">Existing fact-checks</h2>
              <div className="space-y-3">{factChecks.map((e) => <EvidenceCard key={e.evidence_id} e={e} />)}</div>
            </section>
          )}
          {others.length > 0 && (
            <section aria-label="Sources">
              <h2 className="mb-2 text-xl font-medium">Retrieved sources</h2>
              <div className="space-y-3">{others.map((e) => <EvidenceCard key={e.evidence_id} e={e} />)}</div>
            </section>
          )}
        </div>
      )}
      <p className="mt-8 text-sm"><Link to="/claims" className="text-signal underline">All saved claims</Link></p>
    </div>
  );
}

function LocalReview({ review }: { review: LlmReviewOut }) {
  return <div className="mt-3 space-y-2 border border-rule bg-paper p-3 text-sm">
    <h3 className="font-medium">Local model review · {review.model}</h3>
    <p>{review.summary}</p>
    {!!review.evidence_notes.length && <ul className="list-disc space-y-1 pl-5">{review.evidence_notes.map((item) =>
      <li key={item.evidence_id}><span className="text-muted">{item.evidence_id}: </span>{item.note}</li>)}</ul>}
    {!!review.gaps.length && <div><strong>Evidence gaps</strong><ul className="list-disc pl-5">{review.gaps.map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
    {!!review.questions.length && <div><strong>Questions for analyst</strong><ul className="list-disc pl-5">{review.questions.map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
    <p className="text-xs text-muted">{review.notice}</p>
  </div>;
}

