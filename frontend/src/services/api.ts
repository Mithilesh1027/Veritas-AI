import type { AnalysisOut, AnalystAlert, AnalystAlertList, AnalystQueueList, AnalystQueueTask, AnalystReview, AnalystReviewList, AnalystReviewOutcome, ArticleInput, ClaimEvidenceOut, ClaimList, ClaimHistoryOut, EvidenceArticleText, LlmReviewOut, MonitoringWatchList, NarrativeGroupsOut, Phase5Intelligence, RetrievalOut, SystemStatus } from "../types/api";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError(0, "The backend is unreachable. Start it with: uvicorn app.main:app");
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch { /* keep default message */ }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  systemStatus: () => request<SystemStatus>("/api/system/status"),
  analyzeClaim: (claim: string) => post<AnalysisOut>("/api/analyze/claim", { claim }),
  analyzeArticle: (input: ArticleInput) => post<AnalysisOut>("/api/analyze/article", input),
  analyzeUrl: (url: string) => post<AnalysisOut>("/api/analyze/url", { url }),
  analyzeImage: (image: File) => {
    const body = new FormData();
    body.append("image", image);
    return request<AnalysisOut>("/api/analyze/image", { method: "POST", body });
  },
  analysis: (id: string) => request<AnalysisOut>(`/api/analysis/${encodeURIComponent(id)}`),
  retrieveEvidence: (claimId: string) => post<RetrievalOut>(`/api/claims/${encodeURIComponent(claimId)}/retrieve`, {}),
  fetchEvidenceArticleText: (claimId: string, evidenceId: string) => post<EvidenceArticleText>(`/api/claims/${encodeURIComponent(claimId)}/evidence/${encodeURIComponent(evidenceId)}/article-text`, {}),
  claimEvidence: (claimId: string) => request<ClaimEvidenceOut>(`/api/claims/${encodeURIComponent(claimId)}/evidence`),
  claimIntelligence: (claimId: string, runId: string) => request<Phase5Intelligence>(`/api/claims/${encodeURIComponent(claimId)}/intelligence?run_id=${encodeURIComponent(runId)}`),
  claimHistory: (claimId: string) => request<ClaimHistoryOut>(`/api/claims/${encodeURIComponent(claimId)}/history`),
  analystReviews: (claimId: string, runId: string) => request<AnalystReviewList>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/reviews?run_id=${encodeURIComponent(runId)}`),
  saveAnalystReview: (claimId: string, runId: string, outcome: AnalystReviewOutcome, note: string) =>
    post<AnalystReview>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/reviews?run_id=${encodeURIComponent(runId)}`, { outcome, note }),
  analystQueue: (claimId: string, runId: string) => request<AnalystQueueList>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/review-queue?run_id=${encodeURIComponent(runId)}`),
  syncAnalystQueue: (claimId: string, runId: string) => post<AnalystQueueList>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/review-queue/sync?run_id=${encodeURIComponent(runId)}`, {}),
  assignReviewQueueTask: (claimId: string, runId: string, taskId: string, reviewer: string) =>
    post<AnalystQueueTask>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/review-queue/${encodeURIComponent(taskId)}/assign?run_id=${encodeURIComponent(runId)}`, { reviewer }),
  resolveReviewQueueTask: (claimId: string, runId: string, taskId: string, reviewer: string,
    decision: "confirm" | "override" | "dismiss" | "escalate", notes: string, newVerdict: string | null) =>
    post<AnalystQueueTask>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/review-queue/${encodeURIComponent(taskId)}/resolve?run_id=${encodeURIComponent(runId)}`, { reviewer, decision, notes, new_verdict: newVerdict }),
  assistAnalystReview: (claimId: string, runId: string) =>
    post<LlmReviewOut>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/reviews/assist?run_id=${encodeURIComponent(runId)}`, {}),
  analystAlerts: (claimId: string, runId: string) => request<AnalystAlertList>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/alerts?run_id=${encodeURIComponent(runId)}`),
  refreshAnalystAlerts: (claimId: string, runId: string) => post<AnalystAlertList>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/alerts/refresh?run_id=${encodeURIComponent(runId)}`, {}),
  acknowledgeAnalystAlert: (claimId: string, runId: string, alertId: string) => post<AnalystAlert>(`/api/intelligence/claims/${encodeURIComponent(claimId)}/alerts/${encodeURIComponent(alertId)}/acknowledge?run_id=${encodeURIComponent(runId)}`, {}),
  monitoringWatchlist: () => request<MonitoringWatchList>("/api/monitoring/watchlist"),
  addMonitoringWatch: (claimId: string, intervalMinutes = 1440) => post<MonitoringWatchList>("/api/monitoring/watchlist", { claim_id: claimId, interval_minutes: intervalMinutes }),
  removeMonitoringWatch: (claimId: string) => request<void>(`/api/monitoring/watchlist/${encodeURIComponent(claimId)}`, { method: "DELETE" }),
  narratives: () => request<NarrativeGroupsOut>("/api/intelligence/narratives"),
  claims: (limit = 50) => request<ClaimList>(`/api/claims?limit=${limit}`),
};
