import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import type { AnalystReviewOutcome, ClaimHistoryOut, NarrativeGroupsOut, Phase5Intelligence, RetrievalOut } from "../types/api";
import { safeHttpUrl } from "../utils/format";

function useWorkspace() {
  const [selected, setSelected] = useState("");
  const claims = useQuery({ queryKey: ["saved-claims", 200], queryFn: () => api.claims(200) });
  const claimId = selected || claims.data?.items[0]?.claim_id || "";
  const evidence = useQuery({ queryKey: ["claim-evidence", claimId], queryFn: () => api.claimEvidence(claimId), enabled: Boolean(claimId) });
  const retrieval = evidence.data?.retrieval ?? null;
  const intelligence = useQuery({
    queryKey: ["claim-intelligence", claimId, retrieval?.retrieval_id],
    queryFn: () => api.claimIntelligence(claimId, retrieval!.retrieval_id),
    enabled: Boolean(retrieval), retry: false,
  });
  const claim = claims.data?.items.find((item) => item.claim_id === claimId);
  return { claims: claims.data?.items ?? [], claimsLoading: claims.isLoading, claimsError: claims.error,
    claimId, setClaimId: setSelected, claim, evidence: retrieval, evidenceLoading: evidence.isLoading,
    evidenceError: evidence.error, intelligence: intelligence.data, intelligenceLoading: intelligence.isLoading,
    intelligenceError: intelligence.error };
}
type Workspace = ReturnType<typeof useWorkspace>;

function Page({ title, children }: { title: string; children: React.ReactNode }) {
  return <div className="max-w-5xl"><h1 className="text-3xl font-medium">{title}</h1>{children}</div>;
}
function ClaimPicker({ w }: { w: Workspace }) {
  if (w.claimsLoading) return <p className="mt-4 text-sm text-muted">Loading saved claims…</p>;
  if (w.claimsError) return <p role="alert" className="mt-4 text-sm text-verdict-refuted">{w.claimsError.message}</p>;
  if (!w.claims.length) return <p className="mt-4 text-sm text-muted">No saved claims yet. <Link className="text-signal underline" to="/analyze">Analyze a claim</Link> first.</p>;
  return <label className="mt-5 block text-sm">Choose a saved claim
    <select value={w.claimId} onChange={(e) => w.setClaimId(e.target.value)} className="mt-1 block w-full max-w-3xl border border-rule bg-panel px-3 py-2">
      {w.claims.map((c) => <option key={c.claim_id} value={c.claim_id}>{c.text}</option>)}
    </select>
  </label>;
}
function EvidenceState({ w }: { w: Workspace }) {
  if (w.evidenceLoading) return <p className="mt-5 text-sm text-muted">Loading saved evidence…</p>;
  if (w.evidenceError) return <p role="alert" className="mt-5 text-sm text-verdict-refuted">{w.evidenceError.message}</p>;
  if (!w.evidence) return <p className="mt-5 text-sm text-muted">No evidence search has been saved for this claim.</p>;
  return null;
}
function EvidenceLinks({ evidence }: { evidence: RetrievalOut }) {
  const used = evidence.claim_assessment.evidence_links.filter((item) => item.used_in_verdict);
  if (!used.length) return <p className="mt-3 text-sm text-muted">No evidence was used in the current assessment.</p>;
  return <ul className="mt-3 space-y-2 text-sm">{used.map((item) => (
    <li key={item.evidence_id}>
      {safeHttpUrl(item.url) ? <a className="text-signal underline" href={safeHttpUrl(item.url)!} target="_blank" rel="noopener noreferrer">{item.title}</a> : item.title}
      <span className="text-muted"> — {item.relationship.toLowerCase()}, {item.evidence_id}, group {item.source_group}</span>
    </li>))}</ul>;
}

export function VerificationReportPage() {
  const w = useWorkspace(); const r = w.evidence;
  return <Page title="Verification report"><ClaimPicker w={w} /><EvidenceState w={w} />{r && <section className="mt-5 border border-rule bg-panel p-4">
    <p className="text-xs text-muted">Run {r.retrieval_id} · {r.data_mode.toLowerCase()} · {r.status.toLowerCase()}</p>
    <h2 className="mt-2 text-xl font-medium">{r.claim_assessment.verdict.replace(/_/g, " ")}</h2>
    <p className="mt-2">{r.claim_assessment.explanation}</p>
    <p className="mt-2 text-sm text-muted">{r.claim_assessment.counts.supporting} supporting · {r.claim_assessment.counts.contradicting} contradicting · {r.claim_assessment.counts.inconclusive} inconclusive</p>
    <EvidenceLinks evidence={r} />
    <a className="mt-4 inline-block text-signal underline" href={`/api/claims/${encodeURIComponent(r.claim_id)}/verification-report.md?run_id=${encodeURIComponent(r.retrieval_id)}`}>Download this report</a>
  </section>}</Page>;
}

export function EvidenceGraphPage() {
  const w = useWorkspace(); const graph = w.intelligence?.evidence_graph;
  const claimNodes = graph?.nodes.filter((n) => n.kind === "claim") ?? [];
  const evidenceNodes = graph?.nodes.filter((n) => n.kind === "evidence") ?? [];
  const sourceNodes = graph?.nodes.filter((n) => n.kind === "source") ?? [];
  const width = 960;
  const columns = 6;
  const rows = Math.max(1, Math.ceil(Math.max(evidenceNodes.length, sourceNodes.length, 1) / columns));
  const height = 220 + rows * 120;
  const layout = useMemo(() => {
    const map = new Map<string, { x: number; y: number }>();
    claimNodes.forEach((node) => map.set(node.id, { x: width / 2, y: 48 }));
    evidenceNodes.forEach((node, index) => map.set(node.id, {
      x: 80 + (index % columns) * 160, y: 125 + Math.floor(index / columns) * 120,
    }));
    sourceNodes.forEach((node, index) => map.set(node.id, {
      x: 80 + (index % columns) * 160, y: 185 + Math.floor(index / columns) * 120,
    }));
    return map;
  }, [claimNodes, evidenceNodes, sourceNodes]);
  const evidenceLabels = new Map(evidenceNodes.map((node, index) => [node.id, `E${index + 1}`]));
  const sourceLabels = new Map(sourceNodes.map((node, index) => [node.id, `S${index + 1}`]));
  const [selectedEvidence, setSelectedEvidence] = useState("");
  const item = w.evidence?.evidence.find((e) => e.evidence_id === selectedEvidence);
  return <Page title="Evidence graph"><ClaimPicker w={w} /><EvidenceState w={w} />
    {w.intelligenceLoading && <p className="mt-4 text-sm text-muted">Building graph from this saved run…</p>}
    {w.intelligenceError && <p role="alert" className="mt-4 text-sm text-verdict-refuted">Could not build the graph: {w.intelligenceError.message}</p>}
    {graph && <><p className="mt-4 text-sm text-muted">The claim stays at the top; evidence and source nodes are arranged in rows. Hover over a node for its full ID.</p>
      <div className="mt-3 overflow-hidden border border-rule bg-panel p-3"><svg className="h-auto w-full" role="img" aria-label="Claim, evidence, and source relationship graph" width="100%" height={height} viewBox={`0 0 ${width} ${height}`}>
        {graph.edges.map((edge, i) => { const a = layout.get(edge.src), b = layout.get(edge.dst); return a && b ? <g key={`${edge.src}-${edge.dst}-${i}`}>
          <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#79909d" strokeOpacity="0.55" />
          <title>{edge.relation}</title></g> : null; })}
        {graph.nodes.map((node) => { const point = layout.get(node.id); if (!point) return null;
          const fill = node.kind === "claim" ? "#80c2b8" : node.kind === "source" ? "#28343e" : "#1c2730";
          return <g key={node.id} onClick={() => node.kind === "evidence" && setSelectedEvidence(node.id.slice("evidence:".length))} className={node.kind === "evidence" ? "cursor-pointer" : ""}>
            <title>{node.id}{node.kind === "source" && node.domain ? ` · ${node.domain}` : ""}{node.kind === "evidence" && node.stance ? ` · ${node.stance}` : ""}{node.kind === "evidence" ? " — click to open source details" : ""}</title>
            <circle cx={point.x} cy={point.y} r={node.kind === "claim" ? 27 : 23} fill={fill} stroke="#8aa0aa" />
            <text x={point.x} y={point.y + 4} textAnchor="middle" fill="#f1f3f4" fontSize="10">{node.kind === "claim" ? "CLAIM" : node.kind === "evidence" ? evidenceLabels.get(node.id) : sourceLabels.get(node.id)}</text>
          </g>; })}
      </svg></div><p className="mt-2 text-xs text-muted">CLAIM = selected claim · E = evidence item · S = source. Lines show support, contradiction, mention, publisher, citation, or copy relationships.</p>
      {item && <p className="mt-3 text-sm">Selected: {safeHttpUrl(item.url) ? <a className="text-signal underline" href={safeHttpUrl(item.url)!} target="_blank" rel="noopener noreferrer">{item.title}</a> : item.title} <span className="text-muted">({item.relationship.toLowerCase()})</span></p>}
    </>}
  </Page>;
}

export function SourceIntelligencePage() {
  const w = useWorkspace(); const items = w.evidence?.evidence ?? [];
  const domains = new Set(items.filter((e) => !e.is_demo).map((e) => e.domain).filter(Boolean));
  const duplicates = items.filter((e) => e.duplicate_status === "POSSIBLE_DUPLICATE").length;
  return <Page title="Source intelligence"><ClaimPicker w={w} /><EvidenceState w={w} />{w.evidence && <>
    <div className="mt-5 grid gap-3 sm:grid-cols-3"><Metric label="Unique domains" value={String(domains.size)} /><Metric label="Possible duplicates" value={String(duplicates)} /><Metric label="Independent source groups" value={String(w.intelligence?.source_independence.effective_sources ?? "—")} /></div>
    <div className="mt-5 overflow-x-auto"><table className="w-full border-collapse text-left text-sm"><thead><tr className="border-b border-rule text-muted"><th className="p-2">Source</th><th className="p-2">Type</th><th className="p-2">Assessment</th><th className="p-2">Group</th><th className="p-2">Copy status</th></tr></thead>
      <tbody>{items.map((e) => <tr key={e.evidence_id} className="border-b border-rule align-top"><td className="p-2">{safeHttpUrl(e.url) ? <a className="text-signal underline" href={safeHttpUrl(e.url)!} target="_blank" rel="noopener noreferrer">{e.publisher || e.domain || e.title}</a> : e.publisher || e.title}<div className="text-xs text-muted">{e.domain || "domain unavailable"}</div></td><td className="p-2">{e.source_type}</td><td className="p-2">{e.relationship.toLowerCase()}</td><td className="p-2">{e.source_group}</td><td className="p-2">{e.duplicate_status.toLowerCase()}{e.duplicate_of ? ` of ${e.duplicate_of}` : ""}</td></tr>)}</tbody>
    </table></div>{w.intelligence && <p className="mt-3 text-xs text-muted">{w.intelligence.limitations[1]}</p>}
  </>}</Page>;
}
function Metric({ label, value }: { label: string; value: string }) { return <div className="border border-rule bg-panel p-3"><div className="text-xs text-muted">{label}</div><div className="mt-1 text-2xl">{value}</div></div>; }

export function ClaimHistoryPage() {
  const w = useWorkspace();
  const history = useQuery<ClaimHistoryOut>({ queryKey: ["claim-history", w.claimId], queryFn: () => api.claimHistory(w.claimId), enabled: Boolean(w.claimId) });
  return <Page title="Claim history"><ClaimPicker w={w} />
    {history.isLoading && w.claimId && <p className="mt-4 text-sm text-muted">Loading saved search history…</p>}
    {history.error && <p role="alert" className="mt-4 text-sm text-verdict-refuted">{history.error.message}</p>}
    {history.data && <><p className="mt-4 text-sm text-muted">{history.data.count} saved evidence search run{history.data.count === 1 ? "" : "s"} for this claim. Assessments are recalculated from the stored evidence.</p>
      {!history.data.items.length && <p className="mt-4">No retrieval history yet. <Link className="text-signal underline" to={`/evidence/${w.claimId}`}>Find evidence</Link>.</p>}
      <ol className="mt-4 space-y-3">{history.data.items.map((item) => <li key={item.retrieval_id} className="border border-rule bg-panel p-4"><div className="flex flex-wrap items-center justify-between gap-2"><strong>{item.verdict.replace(/_/g, " ")}</strong><time className="text-sm text-muted">{new Date(item.created_at).toLocaleString()}</time></div><p className="mt-1 text-sm text-muted">{item.status} · {item.data_mode} · {item.search_provider} · {item.evidence_count} evidence item{item.evidence_count === 1 ? "" : "s"}</p><p className="mt-1 text-xs text-muted">Evidence mass: support {item.support_mass.toFixed(3)} · refute {item.refute_mass.toFixed(3)}</p>{item.used_evidence_ids.length > 0 && <details className="mt-2 text-xs text-muted"><summary className="cursor-pointer">Show {item.used_evidence_ids.length} used evidence IDs</summary><p className="mt-2 break-all">{item.used_evidence_ids.join(", ")}</p></details>}<a className="mt-2 inline-block text-sm text-signal underline" href={`/api/claims/${encodeURIComponent(w.claimId)}/verification-report.md?run_id=${encodeURIComponent(item.retrieval_id)}`}>Download report for this run</a></li>)}</ol>
    </>}</Page>;
}

type NarrativeClaim = NarrativeGroupsOut["clusters"][number]["claims"][number];
function collapseExactDuplicates(claims: NarrativeClaim[]) {
  const groups = new Map<string, NarrativeClaim[]>();
  for (const claim of claims) {
    const key = claim.text.toLocaleLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
    groups.set(key, [...(groups.get(key) ?? []), claim]);
  }
  return [...groups.values()].map((items) => ({ representative: items[0], occurrences: items }));
}

export function NarrativesPage() {
  const q = useQuery<NarrativeGroupsOut>({ queryKey: ["narrative-groups"], queryFn: api.narratives });
  return <Page title="Narratives"><p className="mt-3 text-sm text-muted">Saved claims grouped by lexical similarity to help find related topics.</p>
    {q.isLoading && <p className="mt-4 text-sm text-muted">Grouping saved claims…</p>}{q.error && <p role="alert" className="mt-4 text-verdict-refuted">{q.error.message}</p>}
    {q.data && <><p className="mt-3 text-sm">{q.data.claim_count} claims · {q.data.clusters.length} groups</p><div className="mt-4 space-y-3">{q.data.clusters.map((cluster) => <section key={cluster.cluster_id} className="border border-rule bg-panel p-4"><h2 className="font-medium">{cluster.label || "Related claims"} <span className="text-xs text-muted">· {cluster.size} claims · {cluster.cluster_id}</span></h2><ul className="mt-2 space-y-3 text-sm">{collapseExactDuplicates(cluster.claims).map(({ representative, occurrences }) => <li key={representative.claim_id}><Link className="text-signal underline" to={`/evidence/${representative.claim_id}`}>{representative.text}</Link><div className="text-xs text-muted">{occurrences.length} saved occurrence{occurrences.length === 1 ? "" : "s"} · latest {new Date(Math.max(...occurrences.map((claim) => Date.parse(claim.created_at)))).toLocaleString()}</div>{occurrences.length > 1 && <details className="mt-1 text-xs text-muted"><summary className="cursor-pointer">Show saved occurrences</summary><ul className="mt-1 space-y-1">{occurrences.map((claim) => <li key={claim.claim_id}><Link className="text-signal underline" to={`/evidence/${claim.claim_id}`}>{claim.claim_id}</Link> · {new Date(claim.created_at).toLocaleString()}</li>)}</ul></details>}</li>)}</ul></section>)}</div><p className="mt-4 text-xs text-muted">{q.data.algorithm} {q.data.limitations.join(" ")}</p></>}
  </Page>;
}

export function MonitoringPage() {
  const w = useWorkspace();
  const qc = useQueryClient();
  const watchlist = useQuery({ queryKey: ["monitoring-watchlist"], queryFn: api.monitoringWatchlist });
  const mutation = useMutation({ mutationFn: (claimId: string) => api.retrieveEvidence(claimId), onSuccess: (run) => {
    qc.invalidateQueries({ queryKey: ["claim-evidence", run.claim_id] });
    qc.invalidateQueries({ queryKey: ["monitoring-watchlist"] });
  } });
  const addWatch = useMutation({ mutationFn: (claimId: string) => api.addMonitoringWatch(claimId), onSuccess: () => qc.invalidateQueries({ queryKey: ["monitoring-watchlist"] }) });
  const removeWatch = useMutation({ mutationFn: api.removeMonitoringWatch, onSuccess: () => qc.invalidateQueries({ queryKey: ["monitoring-watchlist"] }) });
  const watches = watchlist.data?.items ?? [];
  const watched = new Set(watches.map((entry) => entry.claim_id));
  const currentWatched = watched.has(w.claimId);
  return <Page title="Live monitoring"><p className="mt-3 text-sm text-muted">Add a claim to the server-side watchlist to enable scheduled evidence refreshes. Checks run while the backend is online; interval is 24 hours by default. Manual checks are also available.</p><ClaimPicker w={w} />
    {w.claimId && <div className="mt-4 flex flex-wrap gap-2"><button disabled={currentWatched || addWatch.isPending} onClick={() => addWatch.mutate(w.claimId)} className="rounded-sm bg-signal px-3 py-2 text-sm text-paper disabled:opacity-40">{addWatch.isPending ? "Adding…" : "Enable 24 hour monitoring"}</button><button disabled={mutation.isPending} onClick={() => mutation.mutate(w.claimId)} className="rounded-sm border border-rule px-3 py-2 text-sm disabled:opacity-40">{mutation.isPending ? "Checking…" : "Check selected claim now"}</button></div>}
    {(mutation.isError || addWatch.isError || removeWatch.isError || watchlist.isError) && <p role="alert" className="mt-3 text-sm text-verdict-refuted">{(mutation.error || addWatch.error || removeWatch.error || watchlist.error)?.message}</p>}
    <h2 className="mt-6 text-xl">Watchlist ({watches.length})</h2>{!watchlist.isLoading && !watches.length && <p className="mt-2 text-sm text-muted">No claims are scheduled for monitoring.</p>}
    <ul className="mt-3 space-y-2">{watches.map((entry) => <li key={entry.claim_id} className="flex flex-wrap items-center justify-between gap-3 border border-rule bg-panel p-3"><div><Link to={`/evidence/${entry.claim_id}`} className="text-signal underline">{entry.claim_text}</Link><div className="text-xs text-muted">Every {entry.interval_minutes} minutes · next check {new Date(entry.next_check_at).toLocaleString()}{entry.last_checked_at ? ` · last checked ${new Date(entry.last_checked_at).toLocaleString()}` : " · waiting for first check"}{entry.last_run_id ? ` · run ${entry.last_run_id}` : ""}{entry.last_error ? ` · ${entry.last_error}` : ""}</div></div><div className="flex gap-2"><button disabled={mutation.isPending} onClick={() => mutation.mutate(entry.claim_id)} className="text-sm text-signal underline">Check now</button><button disabled={removeWatch.isPending} onClick={() => removeWatch.mutate(entry.claim_id)} className="text-sm text-muted underline">Remove</button></div></li>)}</ul>
  </Page>;
}

export function AlertsPage() {
  const w = useWorkspace(); const intel = w.intelligence;
  const alerts = intel?.review_dashboard.alerts?.open ?? [];
  const queryClient = useQueryClient(); const runId = w.evidence?.retrieval_id ?? "";
  const saved = useQuery({ queryKey: ["analyst-alerts", w.claimId, runId], queryFn: () => api.analystAlerts(w.claimId, runId), enabled: Boolean(w.claimId && runId) });
  const refresh = useMutation({ mutationFn: () => api.refreshAnalystAlerts(w.claimId, runId), onSuccess: () => queryClient.invalidateQueries({ queryKey: ["analyst-alerts", w.claimId, runId] }) });
  const acknowledge = useMutation({ mutationFn: (alertId: string) => api.acknowledgeAnalystAlert(w.claimId, runId, alertId), onSuccess: () => queryClient.invalidateQueries({ queryKey: ["analyst-alerts", w.claimId, runId] }) });
  return <Page title="Alerts"><p className="mt-3 text-sm text-muted">Refresh to persist the deterministic conflict and review signals for this saved evidence run. Acknowledgements are stored with the alert history.</p><ClaimPicker w={w} /><EvidenceState w={w} />
    {w.intelligenceLoading && <p className="mt-4 text-sm text-muted">Checking evidence signals…</p>}{w.intelligenceError && <p role="alert" className="mt-4 text-verdict-refuted">{w.intelligenceError.message}</p>}
    {intel && <><div className="mt-4 flex items-center gap-3"><p className="text-sm">{alerts.length + intel.conflicts.length} current signal{alerts.length + intel.conflicts.length === 1 ? "" : "s"}</p><button disabled={refresh.isPending} onClick={() => refresh.mutate()} className="rounded-sm bg-signal px-3 py-2 text-sm text-paper disabled:opacity-40">{refresh.isPending ? "Refreshing…" : "Refresh and save alert history"}</button></div>
      {(refresh.isError || saved.isError || acknowledge.isError) && <p role="alert" className="mt-2 text-sm text-verdict-refuted">{(refresh.error || saved.error || acknowledge.error)?.message}</p>}
      {(alerts.length > 0 || intel.conflicts.length > 0) && <ul className="mt-3 space-y-2">{alerts.map((alert) => <li key={alert.id} className="border border-verdict-insufficient p-3"><strong>{alert.severity} · {alert.kind}</strong><p className="mt-1 text-sm">{alert.message}</p></li>)}{intel.conflicts.map((conflict, i) => <li key={`${conflict.kind}-${i}`} className="border border-rule bg-panel p-3"><strong>{conflict.severity} · {conflict.kind} conflict</strong><p className="mt-1 text-sm">{conflict.detail}</p><p className="mt-1 text-xs text-muted">Evidence IDs: {conflict.evidence_ids.join(", ")}</p></li>)}</ul>}
      {!alerts.length && !intel.conflicts.length && <p className="mt-2 border border-rule bg-panel p-4">No alert-level conflict was found in this run.</p>}
      {!!saved.data?.items.length && <><h2 className="mt-5 text-xl">Saved alert history</h2><ul className="mt-3 space-y-2">{saved.data.items.map((alert) => <li key={alert.id} className="border border-rule bg-panel p-3"><div className="flex flex-wrap items-center justify-between gap-2"><strong>{alert.severity} · {alert.kind} · {alert.state}</strong>{alert.state === "OPEN" && <button disabled={acknowledge.isPending} onClick={() => acknowledge.mutate(alert.id)} className="text-sm text-signal underline">Acknowledge</button>}</div><p className="mt-1 text-sm">{alert.message}</p>{alert.evidence_ids.length > 0 && <p className="mt-1 text-xs text-muted">Evidence IDs: {alert.evidence_ids.join(", ")}</p>}<p className="mt-1 text-xs text-muted">First seen {new Date(alert.first_seen_at).toLocaleString()} · Last seen {new Date(alert.last_seen_at).toLocaleString()}</p></li>)}</ul></>}
    </>}
  </Page>;
}

export function AnalystDashboardPage() {
  const w = useWorkspace(); const intel: Phase5Intelligence | undefined = w.intelligence;
  const queryClient = useQueryClient();
  const [reviewOutcome, setReviewOutcome] = useState<AnalystReviewOutcome>("INCONCLUSIVE");
  const [reviewNote, setReviewNote] = useState("");
  const [queueReviewer, setQueueReviewer] = useState("Local analyst");
  const [queueDecision, setQueueDecision] = useState<"confirm" | "override" | "dismiss" | "escalate">("confirm");
  const [queueVerdict, setQueueVerdict] = useState("INCONCLUSIVE");
  const [queueNotes, setQueueNotes] = useState("");
  const runId = w.evidence?.retrieval_id ?? "";
  const queue = useQuery({ queryKey: ["analyst-review-queue", w.claimId, runId],
    queryFn: () => api.analystQueue(w.claimId, runId), enabled: Boolean(w.claimId && runId) });
  const invalidateQueue = () => queryClient.invalidateQueries({ queryKey: ["analyst-review-queue", w.claimId, runId] });
  const syncQueue = useMutation({ mutationFn: () => api.syncAnalystQueue(w.claimId, runId), onSuccess: invalidateQueue });
  const assignQueueTask = useMutation({ mutationFn: (taskId: string) => api.assignReviewQueueTask(w.claimId, runId, taskId, queueReviewer), onSuccess: invalidateQueue });
  const resolveQueueTask = useMutation({ mutationFn: (taskId: string) => api.resolveReviewQueueTask(
    w.claimId, runId, taskId, queueReviewer, queueDecision, queueNotes,
    queueDecision === "override" ? queueVerdict : null),
    onSuccess: () => { setQueueNotes(""); invalidateQueue(); } });
  const reviews = useQuery({ queryKey: ["analyst-reviews", w.claimId, runId],
    queryFn: () => api.analystReviews(w.claimId, runId), enabled: Boolean(w.claimId && runId) });
  const saveReview = useMutation({ mutationFn: () => api.saveAnalystReview(w.claimId, runId, reviewOutcome, reviewNote),
    onSuccess: () => { setReviewNote(""); queryClient.invalidateQueries({ queryKey: ["analyst-reviews", w.claimId, runId] }); } });
  return <Page title="Analyst dashboard"><p className="mt-3 text-sm text-muted">Human review signals for a saved evidence run. This view does not change the Phase 4 verdict.</p><ClaimPicker w={w} /><EvidenceState w={w} />
    {w.intelligenceLoading && <p className="mt-4 text-sm text-muted">Preparing review notes…</p>}{w.intelligenceError && <p role="alert" className="mt-4 text-verdict-refuted">{w.intelligenceError.message}</p>}
    {intel && <><section className="mt-5 border border-rule bg-panel p-4"><h2 className="text-xl font-medium">Review status: {intel.skeptic_review.outcome.replace("_", " ")}</h2><p className="mt-2 text-sm">{intel.skeptic_review.objections.length ? `${intel.skeptic_review.objections.length} rule-based note(s) require consideration.` : "No rule-based review notes were raised for this run."}</p></section>
      <section className="mt-5 border border-rule bg-panel p-4"><h2 className="text-xl font-medium">Persistent reviewer queue</h2><p className="mt-1 text-sm text-muted">Generated skeptic tasks are saved for this evidence run. Reviewer decisions are recorded here and do not alter the automated verdict.</p>
        <label className="mt-3 block max-w-xl text-sm">Reviewer name<input value={queueReviewer} onChange={(event) => setQueueReviewer(event.target.value)} maxLength={120} className="mt-1 block w-full border border-rule bg-panel px-3 py-2" /></label>
        <button onClick={() => syncQueue.mutate()} disabled={syncQueue.isPending || !queueReviewer.trim()} className="mt-3 rounded-sm border border-rule px-3 py-2 text-sm disabled:opacity-40">{syncQueue.isPending ? "Updating queue…" : "Refresh generated tasks"}</button>
        <p className="mt-2 text-xs text-muted">{queue.data?.items.filter((item) => item.status === "PENDING").length ?? 0} pending · {queue.data?.items.filter((item) => item.status === "ASSIGNED").length ?? 0} assigned · {queue.data?.items.filter((item) => item.status === "RESOLVED").length ?? 0} resolved</p>
        {queue.isError && <p role="alert" className="mt-2 text-sm text-verdict-refuted">Could not load the reviewer queue: {queue.error.message}</p>}
        {(syncQueue.isError || assignQueueTask.isError || resolveQueueTask.isError) && <p role="alert" className="mt-2 text-sm text-verdict-refuted">{(syncQueue.error || assignQueueTask.error || resolveQueueTask.error)?.message}</p>}
        {!queue.data?.items.length && !queue.isLoading && <p className="mt-3 text-sm text-muted">No tasks are saved yet. Refresh generated tasks to store the current skeptic-review items.</p>}
        <ul className="mt-3 space-y-3">{queue.data?.items.map((task) => <li key={task.id} className="border border-rule p-3">
          <div className="flex flex-wrap items-center gap-2"><strong>{task.status}</strong><span className="text-xs text-muted">Priority {task.priority}{task.assignee ? ` · ${task.assignee}` : ""}</span></div>
          <ul className="mt-2 list-disc pl-5 text-sm">{task.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
          {task.status === "PENDING" && <button onClick={() => assignQueueTask.mutate(task.id)} disabled={assignQueueTask.isPending || !queueReviewer.trim()} className="mt-3 rounded-sm border border-rule px-3 py-2 text-sm disabled:opacity-40">Assign to me</button>}
          {task.status === "ASSIGNED" && task.assignee === queueReviewer.trim() && <form className="mt-3 space-y-3" onSubmit={(event) => { event.preventDefault(); resolveQueueTask.mutate(task.id); }}>
            <label className="block text-sm">Decision<select value={queueDecision} onChange={(event) => setQueueDecision(event.target.value as typeof queueDecision)} className="mt-1 block w-full max-w-xl border border-rule bg-panel px-3 py-2"><option value="confirm">Confirm concern</option><option value="override">Record proposed override</option><option value="dismiss">Dismiss task</option><option value="escalate">Escalate for another reviewer</option></select></label>
            {queueDecision === "override" && <label className="block text-sm">Proposed verdict<select value={queueVerdict} onChange={(event) => setQueueVerdict(event.target.value)} className="mt-1 block w-full max-w-xl border border-rule bg-panel px-3 py-2"><option value="SUPPORTS">Supports</option><option value="REFUTES">Refutes</option><option value="INCONCLUSIVE">Inconclusive</option><option value="CONFLICTING">Conflicting</option></select></label>}
            <label className="block text-sm">Reviewer notes<textarea value={queueNotes} onChange={(event) => setQueueNotes(event.target.value)} maxLength={5000} rows={2} className="mt-1 block w-full border border-rule bg-panel p-3" /></label>
            <button disabled={resolveQueueTask.isPending} className="rounded-sm bg-signal px-3 py-2 text-sm text-paper disabled:opacity-40">{resolveQueueTask.isPending ? "Saving…" : "Resolve task"}</button>
          </form>}
          {task.status === "RESOLVED" && <p className="mt-2 text-sm">Decision: {task.decision}{task.new_verdict ? ` · proposed ${task.new_verdict}` : ""}{task.notes ? ` · ${task.notes}` : ""}</p>}
        </li>)}</ul>
      </section>
      <section className="mt-5 border border-rule bg-panel p-4"><h2 className="text-xl font-medium">Record analyst decision</h2><p className="mt-1 text-sm text-muted">This human review is saved with the selected claim and evidence run. It does not change the automated verdict.</p>
        <form className="mt-3 space-y-3" onSubmit={(event) => { event.preventDefault(); saveReview.mutate(); }}>
          <label className="block text-sm">Decision<select value={reviewOutcome} onChange={(event) => setReviewOutcome(event.target.value as AnalystReviewOutcome)} className="mt-1 block w-full max-w-xl border border-rule bg-panel px-3 py-2">
            <option value="SUPPORTS">Evidence supports the claim</option><option value="REFUTES">Evidence refutes the claim</option><option value="INCONCLUSIVE">Inconclusive</option><option value="CONFLICTING">Evidence is conflicting</option><option value="NEEDS_MORE_EVIDENCE">Needs more evidence</option>
          </select></label>
          <label className="block text-sm">Review note (optional)<textarea value={reviewNote} onChange={(event) => setReviewNote(event.target.value)} maxLength={5000} rows={3} className="mt-1 block w-full border border-rule bg-panel p-3" /></label>
          <button disabled={saveReview.isPending} className="rounded-sm bg-signal px-3 py-2 text-sm text-paper disabled:opacity-40">{saveReview.isPending ? "Saving…" : "Save review"}</button>
          {saveReview.isError && <p role="alert" className="text-sm text-verdict-refuted">{saveReview.error.message}</p>}
        </form>
        {reviews.isError && <p role="alert" className="mt-3 text-sm text-verdict-refuted">Could not load saved reviews: {reviews.error.message}</p>}
        <h3 className="mt-5 font-medium">Saved review history ({reviews.data?.items.length ?? 0})</h3>
        {!reviews.data?.items.length && !reviews.isLoading && <p className="mt-2 text-sm text-muted">No analyst decisions recorded for this evidence run.</p>}
        <ul className="mt-2 space-y-2">{reviews.data?.items.map((review) => <li key={review.id} className="border border-rule p-3"><strong>{review.outcome.split("_").join(" ")}</strong><span className="ml-2 text-xs text-muted">{review.reviewer} · {new Date(review.created_at).toLocaleString()}</span>{review.note && <p className="mt-1 text-sm">{review.note}</p>}</li>)}</ul>
      </section>
      <ul className="mt-3 space-y-2">{intel.skeptic_review.objections.map((note) => <li key={note.code} className="border border-rule p-3"><strong>{note.severity} · {note.code}</strong><p className="mt-1 text-sm">{note.message}</p></li>)}</ul>
      {!!intel.conflicts.length && <section className="mt-5"><h2 className="text-xl">Evidence needing comparison</h2><ul className="mt-2 space-y-2">{intel.conflicts.map((item, i) => <li key={`${item.kind}-${i}`} className="border border-verdict-insufficient p-3"><strong>{item.kind} · {item.severity}</strong><p>{item.detail}</p><p className="text-xs text-muted">Evidence IDs: {item.evidence_ids.join(", ")}</p></li>)}</ul></section>}
      <Link className="mt-4 inline-block text-signal underline" to={`/evidence/${w.claimId}`}>Open evidence and source links</Link>
    </>}
  </Page>;
}

