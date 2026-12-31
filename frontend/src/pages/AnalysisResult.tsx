import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "../services/api";
import { ClaimCard } from "../components/ClaimCard";

export default function AnalysisResult() {
  const { id = "" } = useParams();
  const { data, isLoading, error } = useQuery({ queryKey: ["analysis", id], queryFn: () => api.analysis(id), retry: false });

  if (isLoading) return <p className="text-muted">Loading analysis…</p>;
  if (error || !data) return <p role="alert" className="text-verdict-refuted">{error?.message ?? "Analysis not found."}</p>;

  const ml = data.ml_signal;
  const skipped = data.sentences.filter((s) => !s.is_claim);
  return (
    <div className="max-w-3xl">
      <h1 className="text-3xl font-medium">Extracted claims</h1>
      <p className="mt-2 text-sm text-muted">
        {data.claim_count} claim{data.claim_count === 1 ? "" : "s"} from {data.sentence_count} sentence{data.sentence_count === 1 ? "" : "s"} ·
        pipeline {data.pipeline_version} · {data.duration_ms} ms · {data.data_mode === "DEMO" ? "demo mode" : "live mode"}
      </p>
      <p className="mt-2 text-sm text-muted">Claims are extracted but not checked yet. Choose “Check this claim against evidence” below to search sources and see its result.</p>

      <section className="mt-5 border-l-2 border-rule pl-4 text-sm" aria-label="ML classifier">
        <div><span className="text-muted">ML classifier: </span><span className="font-medium">{ml.label}</span></div>
        {ml.probability != null && <div><span className="text-muted">Model score: </span>{ml.probability.toFixed(3)}{ml.model_name ? ` · ${ml.model_name}` : ""}</div>}
        <div className="text-muted">{ml.message}</div>
        {ml.probability != null && <div className="text-xs text-muted">This score is not a truth probability and does not affect evidence-based assessment.</div>}
      </section>

      {data.warnings.map((w) => <p key={w} role="status" className="mt-4 text-sm text-verdict-insufficient">{w}</p>)}

      <div className="mt-6 space-y-3">{data.claims.map((c) => <ClaimCard key={c.claim_id} claim={c} />)}</div>

      {skipped.length > 0 && (
        <details className="mt-8">
          <summary className="cursor-pointer text-sm text-signal">{skipped.length} sentence{skipped.length === 1 ? "" : "s"} not treated as claims</summary>
          <ul className="mt-2 space-y-2 text-sm">
            {skipped.map((s) => (
              <li key={s.index} className="border-b border-rule pb-2">
                <div>{s.text}</div>
                <div className="text-xs text-muted">checkability {s.checkability.toFixed(2)} (needs ≥ 0.50): {s.signals.filter((x) => x.weight < 0).map((x) => x.detail).join("; ") || "too few factual signals"}</div>
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="mt-8 text-sm"><Link to="/claims" className="text-signal underline">All saved claims</Link></p>
    </div>
  );
}
