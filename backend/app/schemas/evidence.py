from datetime import datetime
from typing import Any

from pydantic import BaseModel, field_validator

from app.schemas._dt import as_utc


class QueryOut(BaseModel):
    id: str
    text: str
    mode: str
    method: str
    purpose: str
    domain: str | None
    status: str
    result_count: int
    error_kind: str | None
    error_message: str | None


class FactCheckStatus(BaseModel):
    status: str
    result_count: int
    error_kind: str | None = None
    message: str | None = None


class EvidenceOut(BaseModel):
    evidence_id: str
    claim_id: str
    kind: str
    provider: str
    is_demo: bool
    title: str
    url: str | None
    domain: str | None
    publisher: str | None
    snippet: str
    article_text_saved: bool = False
    article_fetched_at: datetime | None = None
    published_at: datetime | None
    date_precision: str | None
    date_source: str | None
    domain_category: str
    source_type: str
    source_type_basis: str
    relationship: str
    assessment_explanation: str
    nli_label: str
    nli_method: str
    nli_scores: dict[str, float] | None
    similarity_score: float | None
    similarity_method: str
    temporal_relevance: float | None
    temporal_explanation: str
    assessment_weight: float
    source_group: str
    independence_basis: str
    used_in_verdict: bool
    use_reason: str
    relevance: float | None
    retrieved_via: list[dict[str, str]]
    duplicate_status: str
    duplicate_of: str | None
    duplicate_similarity: float | None
    duplicate_reason: str | None
    factcheck: dict[str, Any] | None
    retrieved_at: datetime

    _utc = field_validator("published_at", "retrieved_at", mode="before")(as_utc)


class EvidenceArticleTextOut(BaseModel):
    evidence_id: str
    title: str
    url: str
    fetched_url: str
    text: str
    fetched_at: datetime

    _utc = field_validator("fetched_at", mode="before")(as_utc)


class Counts(BaseModel):
    total: int
    unique: int
    possible_duplicates: int
    fact_checks: int
    with_date: int


class AssessmentCounts(BaseModel):
    supporting: int
    contradicting: int
    inconclusive: int


class AssessmentEvidenceLink(BaseModel):
    evidence_id: str
    title: str
    url: str | None
    relationship: str
    nli_label: str
    similarity_score: float | None
    similarity_method: str | None
    temporal_relevance: float | None
    temporal_explanation: str | None
    assessment_weight: float | None
    source_group: str | None
    independence_basis: str | None
    used_in_verdict: bool
    use_reason: str


class ClaimAssessment(BaseModel):
    verdict: str
    explanation: str
    counts: AssessmentCounts
    aggregation: dict[str, Any]
    used_evidence_ids: list[str]
    evidence_links: list[AssessmentEvidenceLink]

class RetrievalOut(BaseModel):
    retrieval_id: str
    claim_id: str
    claim_text: str
    status: str
    data_mode: str
    search_provider: str
    factcheck_provider: str
    queries: list[QueryOut]
    factcheck: FactCheckStatus
    notices: list[str]
    counts: Counts
    evidence: list[EvidenceOut]
    claim_assessment: ClaimAssessment
    duration_ms: int
    created_at: datetime

    _utc = field_validator("created_at", mode="before")(as_utc)


class ClaimEvidenceOut(BaseModel):
    claim_id: str
    claim_text: str
    run_count: int
    retrieval: RetrievalOut | None
