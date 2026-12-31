export type ComponentState = "CONFIGURED" | "NOT_CONFIGURED" | "AVAILABLE" | "UNAVAILABLE";

export interface SystemStatus {
  app: string;
  version: string;
  data_mode: "DEMO" | "LIVE";
  database: ComponentState;
  database_error: string | null;
  search_provider: ComponentState;
  factcheck_provider: ComponentState;
  llm_provider: ComponentState;
  ml_classifier: ComponentState;
  search_backend: string;
  factcheck_backend: string;
  notice: string;
}

export interface LlmReviewOut { provider: "local"; model: string; summary: string;
  evidence_notes: { evidence_id: string; note: string }[]; gaps: string[]; questions: string[]; notice: string }

export type Verdict =
  | "SUPPORTED" | "REFUTED" | "NOT_ENOUGH_EVIDENCE" | "CONFLICTING_EVIDENCE" | "POTENTIALLY_MISLEADING";

export interface MlSignal {
  label: string;
  probability: number | null;
  model_name: string | null;
  model_version: string | null;
  message: string;
}
export interface EntityOut { text: string; entity_type: string; title: string | null }
export interface NumberOut { raw: string; value: string; kind: string; unit: string | null; currency: string | null }
export interface DateOut { raw: string; kind: string; iso: string | null }
export interface LocationOut { text: string; kind: string }
export interface Signal { name: string; weight: number; detail: string }
export interface CanonicalClaim {
  parsed: boolean; subject: string | null; predicate: string | null; object: string | null;
  amount: string | null; currency: string | null; quantity: { value: string; unit: string | null } | null;
  percent: string | null; location: string | null; date: string | null;
}
export interface ClaimOut {
  claim_id: string; analysis_id: string; ordinal: number; text: string; source_sentence: string;
  sentence_index: number; derivation: "SENTENCE" | "CLAUSE" | "CORE" | "FACET"; attribution: string | null;
  unresolved_reference: boolean; claim_type: string; checkability: number; importance: number;
  score_breakdown: { checkability_signals: Signal[]; importance_components: Signal[]; type_keywords: string[]; threshold: number };
  entities: EntityOut[]; numbers: NumberOut[]; dates: DateOut[]; locations: LocationOut[]; canonical: CanonicalClaim;
}
export interface SentenceOut {
  index: number; text: string; is_headline: boolean; checkability: number; is_claim: boolean; signals: Signal[];
}
export interface AnalysisOut {
  analysis_id: string; mode: "ARTICLE" | "CLAIM"; status: string; created_at: string; data_mode: "DEMO" | "LIVE";
  pipeline_version: string; duration_ms: number; ml_signal: MlSignal; sentence_count: number; claim_count: number;
  claims: ClaimOut[]; sentences: SentenceOut[]; warnings: string[];
}
export interface ClaimList { total: number; items: ClaimOut[] }
export interface ArticleInput { headline?: string; text: string; source_url?: string; published_at?: string }

export interface QueryOut {
  id: string; text: string; mode: "SUPPORT" | "SKEPTIC" | "OFFICIAL" | "FACT_CHECK"; method: string; purpose: string;
  domain: string | null; status: "OK" | "ERROR" | "SKIPPED"; result_count: number; error_kind: string | null; error_message: string | null;
}
export interface FactCheckStatus { status: "OK" | "ERROR" | "NOT_CONFIGURED"; result_count: number; error_kind: string | null; message: string | null }
export interface EvidenceOut {
  evidence_id: string; claim_id: string; kind: "WEB" | "NEWS" | "FACT_CHECK"; provider: string; is_demo: boolean; title: string; url: string | null;
  domain: string | null; publisher: string | null; snippet: string; published_at: string | null;
  article_text_saved: boolean; article_fetched_at: string | null;
  date_precision: "DATETIME" | "DAY" | "MONTH" | null; date_source: "PROVIDER" | "URL" | "SNIPPET" | null;
  domain_category: string; source_type: string; source_type_basis: string; relationship: string; assessment_explanation: string; relevance: number | null;
  nli_label: "SUPPORTS" | "REFUTES" | "NEUTRAL" | "IRRELEVANT"; nli_method: string; nli_scores: { supports: number; refutes: number; neutral: number } | null;
  similarity_score: number | null; similarity_method: string; temporal_relevance: number | null; temporal_explanation: string;
  assessment_weight: number; source_group: string; independence_basis: string; used_in_verdict: boolean; use_reason: string;
  retrieved_via: { query_id: string; mode: string }[]; duplicate_status: "UNIQUE" | "POSSIBLE_DUPLICATE";
  duplicate_of: string | null; duplicate_similarity: number | null; duplicate_reason: string | null;
  factcheck: { claim_reviewed: string | null; claimant: string | null; rating: string | null; language: string | null } | null;
  retrieved_at: string;
}
export interface EvidenceArticleText { evidence_id: string; title: string; url: string; fetched_url: string; text: string; fetched_at: string }
export interface RetrievalOut {
  retrieval_id: string; claim_id: string; claim_text: string; status: "COMPLETED" | "PARTIAL" | "FAILED"; data_mode: "DEMO" | "LIVE";
  search_provider: string; factcheck_provider: string; queries: QueryOut[]; factcheck: FactCheckStatus; notices: string[];
  counts: { total: number; unique: number; possible_duplicates: number; fact_checks: number; with_date: number };
  evidence: EvidenceOut[];
  claim_assessment: {
    verdict: Verdict; explanation: string;
    counts: { supporting: number; contradicting: number; inconclusive: number };
    aggregation: { support_mass: number; refute_mass: number; neutral_mass: number; alpha: number; beta: number;
      posterior_support_probability: number; posterior_refute_probability: number; decision_probability: number;
      confidence: number | null; confidence_definition: string; effective_independent_sources: number;
      independent_clusters_used: number; rule_trace: string[]; warnings: string[] };
    used_evidence_ids: string[];
    evidence_links: { evidence_id: string; title: string; url: string | null; relationship: string; nli_label: string;
      similarity_score: number | null; similarity_method: string | null; temporal_relevance: number | null;
      temporal_explanation: string | null; assessment_weight: number | null; source_group: string | null;
      independence_basis: string | null; used_in_verdict: boolean; use_reason: string }[];
  };
  duration_ms: number; created_at: string;
}
export interface ClaimEvidenceOut { claim_id: string; claim_text: string; run_count: number; retrieval: RetrievalOut | null }


export interface Phase5Intelligence {
  claim_id: string; retrieval_id: string; persistence: "ON_DEMAND_READ_ONLY"; limitations: string[];
  evidence_graph: { nodes: { id: string; kind: string; domain?: string; stance?: string }[]; edges: { src: string; dst: string; relation: string }[] };
  narrative: { cluster_id: string | null; clusters: Record<string, string[]> };
  source_independence: { raw_sources: number; effective_sources: number; groups: string[][];
    links: { source_a: string; source_b: string; reason: string }[] };
  copy_matches: { original_evidence_id: string; copy_evidence_id: string; jaccard: number;
    containment: number; kind: string; direction_known: boolean }[];
  conflicts: { kind: string; evidence_ids: string[]; severity: string; detail: string }[];
  skeptic_review: { outcome: "uphold" | "downgrade" | "needs_review";
    objections: { code: string; severity: string; message: string }[] };
  review_dashboard: { queue: { pending: number; assigned: number; resolved: number };
    alerts?: { counts: Record<string, number>; open: { id: string; kind: string; severity: string;
      message: string; claim_id: string | null }[] } };
  timeline: { timestamp: string; kind: string; detail: Record<string, unknown> }[];
  evidence_ids_analyzed: string[]; excluded_demo_evidence_ids: string[];
}

export type AnalystReviewOutcome = "SUPPORTS" | "REFUTES" | "INCONCLUSIVE" | "CONFLICTING" | "NEEDS_MORE_EVIDENCE";
export interface AnalystReview { id: string; claim_id: string; run_id: string; outcome: AnalystReviewOutcome;
  note: string | null; reviewer: string; created_at: string }
export interface AnalystReviewList { claim_id: string; run_id: string; items: AnalystReview[] }
export interface AnalystQueueTask { id: string; claim_id: string; run_id: string; fingerprint: string; reasons: string[];
  priority: number; status: "PENDING" | "ASSIGNED" | "RESOLVED"; assignee: string | null;
  decision: "confirm" | "override" | "dismiss" | "escalate" | null;
  new_verdict: "SUPPORTS" | "REFUTES" | "INCONCLUSIVE" | "CONFLICTING" | null;
  notes: string; created_at: string; resolved_at: string | null }
export interface AnalystQueueList { claim_id: string; run_id: string; items: AnalystQueueTask[] }
export interface AnalystAlert { id: string; claim_id: string; run_id: string; fingerprint: string; kind: string;
  severity: string; message: string; evidence_ids: string[]; state: "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
  first_seen_at: string; last_seen_at: string }
export interface AnalystAlertList { claim_id: string; run_id: string; items: AnalystAlert[] }
export interface MonitoringWatch { claim_id: string; claim_text: string; enabled: boolean; interval_minutes: number;
  next_check_at: string; last_checked_at: string | null; last_run_id: string | null; last_error: string | null }
export interface MonitoringWatchList { items: MonitoringWatch[] }


export interface ClaimHistoryOut { claim_id: string; claim_text: string; count: number; items: {
  retrieval_id: string; created_at: string; status: string; data_mode: string; search_provider: string;
  evidence_count: number; used_evidence_ids: string[]; verdict: string; support_mass: number; refute_mass: number;
}[] }
export interface NarrativeGroupsOut { claim_count: number; algorithm: string; limitations: string[]; clusters: {
  cluster_id: string; label: string; size: number; claims: { claim_id: string; text: string; created_at: string }[];
}[] }
