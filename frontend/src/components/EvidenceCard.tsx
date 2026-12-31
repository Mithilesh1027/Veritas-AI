import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";
import type { EvidenceOut } from "../types/api";
import { formatDate, safeHttpUrl } from "../utils/format";

const kindLabel = { WEB: "Web page", NEWS: "News", FACT_CHECK: "Fact-check" } as const;
const modeLabel: Record<string, string> = {
  SUPPORT: "found by a claim-wording search", SKEPTIC: "found by a skeptic search (denials, corrections, fact-checks)",
  OFFICIAL: "found by an official-domain search", FACT_CHECK: "found in a fact-check database",
};
const dateNote = { PROVIDER: "", URL: " (read from the page address)", SNIPPET: " (inferred from the text, may be an event date)" } as const;

export function EvidenceCard({ e }: { e: EvidenceOut }) {
  const [articleText, setArticleText] = useState("");
  const queryClient = useQueryClient();
  const fetchArticle = useMutation({
    mutationFn: () => api.fetchEvidenceArticleText(e.claim_id, e.evidence_id),
    onSuccess: (result) => {
      setArticleText(result.text);
      queryClient.invalidateQueries({ queryKey: ["claim-evidence", e.claim_id] });
      queryClient.invalidateQueries({ queryKey: ["claim-intelligence", e.claim_id] });
    },
  });
  const date = formatDate(e);
  const link = safeHttpUrl(e.url);
  const modes = [...new Set(e.retrieved_via.map((v) => v.mode))];
  return (
    <article className="border border-rule bg-panel p-4" data-testid="evidence-card">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="rounded-sm border border-rule px-1.5 py-0.5">{kindLabel[e.kind]}</span>
        {e.is_demo && <span className="rounded-sm border border-verdict-insufficient px-1.5 py-0.5 text-verdict-insufficient">DEMO DATA</span>}
        {e.duplicate_status === "POSSIBLE_DUPLICATE" && (
          <span className="rounded-sm border border-verdict-conflicting px-1.5 py-0.5 text-verdict-conflicting">Possible duplicate</span>
        )}
      </div>
      <h3 className="mt-2 font-serif text-lg leading-snug">{e.title}</h3>
      <p className="mt-1 text-sm text-muted">
        {e.publisher ?? e.domain ?? "Unknown source"}{e.domain && e.publisher ? ` · ${e.domain}` : ""} ·{" "}
        {date ? <>{e.kind === "FACT_CHECK" ? "Reviewed" : "Published"} {date}{e.date_source ? dateNote[e.date_source] : ""}</> : "Date unknown"}
      </p>
      {e.snippet && <p className="mt-2 text-sm">{e.snippet}</p>}
      {e.factcheck && (
        <dl className="mt-2 text-sm">
          {e.factcheck.rating && <div><span className="text-muted">Publisher's rating: </span>{e.factcheck.rating}</div>}
          {e.factcheck.claim_reviewed && <div><span className="text-muted">Claim reviewed: </span>{e.factcheck.claim_reviewed}</div>}
          {e.factcheck.claimant && <div><span className="text-muted">Claimant: </span>{e.factcheck.claimant}</div>}
          <div className="text-xs text-muted">A fact-check is evidence from a publisher, not a final verdict.</div>
        </dl>
      )}
      {e.duplicate_status === "POSSIBLE_DUPLICATE" && (
        <p className="mt-2 text-xs text-muted">
          Wording is {Math.round((e.duplicate_similarity ?? 0) * 100)}% similar to an earlier result, so it will not be counted as an independent source.
        </p>
      )}
      <dl className="mt-3 grid grid-cols-[9rem_1fr] gap-x-3 gap-y-1 border-t border-rule pt-3 text-xs">
        <dt className="text-muted">Source type</dt><dd>{e.source_type} <span className="text-muted">({e.source_type_basis})</span></dd>
        <dt className="text-muted">Assessment</dt><dd>{e.relationship.toLowerCase()} — {e.assessment_explanation}</dd>
        <dt className="text-muted">NLI assessment</dt><dd>{e.nli_label ?? "Not assessed"}{e.nli_scores ? ` · support ${e.nli_scores.supports.toFixed(3)}, refute ${e.nli_scores.refutes.toFixed(3)}, neutral ${e.nli_scores.neutral.toFixed(3)} (${e.nli_method})` : ""}</dd>
        <dt className="text-muted">Sentence similarity</dt><dd>{e.similarity_score == null ? "Unavailable" : `${e.similarity_score.toFixed(3)} cosine (${e.similarity_method}); relevance gate only, not confidence`}</dd>
        <dt className="text-muted">Temporal relevance</dt><dd>{e.temporal_relevance == null ? (e.temporal_explanation ?? "Not available") : `${e.temporal_relevance.toFixed(3)} weight · ${e.temporal_explanation}`}</dd>
        <dt className="text-muted">Verdict use</dt><dd>{e.used_in_verdict ? `Included in ${e.source_group} · weight ${e.assessment_weight.toFixed(3)}` : (e.use_reason ?? "Not included")}{e.independence_basis ? ` · ${e.independence_basis}` : ""}</dd>
        <dt className="text-muted">How it was found</dt><dd>{modes.map((m) => modeLabel[m] ?? m).join("; ")}</dd>
      </dl>
      <div className="mt-3 text-sm">
        {link ? (
          <a href={link} target="_blank" rel="noopener noreferrer" className="text-signal underline">Open source</a>
        ) : (
          <span className="text-muted">{e.is_demo ? "No link: this is demo data" : "No link available"}</span>
        )}
      </div>
      {!e.is_demo && link && <div className="mt-3 border-t border-rule pt-3">
        <button type="button" disabled={fetchArticle.isPending} onClick={() => fetchArticle.mutate()}
          className="text-sm text-signal underline disabled:opacity-40">
          {fetchArticle.isPending ? "Fetching article text…" : e.article_text_saved ? "Load saved full article text" : "Fetch full article text"}
        </button>
        {fetchArticle.isError && <p role="alert" className="mt-2 text-xs text-verdict-refuted">{fetchArticle.error.message}</p>}
        {articleText && <details open className="mt-3 border border-rule p-3">
          <summary className="cursor-pointer text-sm font-medium">Full article text · {articleText.length.toLocaleString()} characters</summary>
          <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap break-words text-sm font-sans">{articleText}</pre>
          <p className="mt-2 text-xs text-muted">Fetched source text is stored locally for this evidence item and used in the next evidence assessment.</p>
        </details>}
      </div>}
    </article>
  );
}
