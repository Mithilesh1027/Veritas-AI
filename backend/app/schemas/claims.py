from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.schemas._dt import as_utc


class ClaimRequest(BaseModel):
    claim: str = Field(max_length=2000)

    @field_validator("claim")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 5:
            raise ValueError("Enter a claim of at least 5 characters.")
        return v


class ArticleRequest(BaseModel):
    headline: str | None = Field(default=None, max_length=500)
    text: str = Field(max_length=200_000)
    source_url: HttpUrl | None = None  # validated only; never fetched in this phase
    published_at: datetime | None = None

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Article text is empty.")
        return v


class ArticleUrlRequest(BaseModel):
    url: HttpUrl


class EntityOut(BaseModel):
    text: str
    entity_type: str
    title: str | None = None


class MlSignal(BaseModel):
    label: str
    probability: float | None
    model_name: str | None
    model_version: str | None
    message: str


class ClaimOut(BaseModel):
    claim_id: str
    analysis_id: str
    ordinal: int
    text: str
    source_sentence: str
    sentence_index: int
    derivation: str
    attribution: str | None
    unresolved_reference: bool
    claim_type: str
    checkability: float
    importance: float
    score_breakdown: dict[str, Any]
    entities: list[EntityOut]
    numbers: list[dict[str, Any]]
    dates: list[dict[str, Any]]
    locations: list[dict[str, Any]]
    canonical: dict[str, Any]


class SentenceOut(BaseModel):
    index: int
    text: str
    is_headline: bool
    checkability: float
    is_claim: bool
    signals: list[dict[str, Any]]


class AnalysisOut(BaseModel):
    analysis_id: str
    mode: str
    status: str
    created_at: datetime
    data_mode: str
    pipeline_version: str
    duration_ms: int
    ml_signal: MlSignal
    sentence_count: int
    claim_count: int
    claims: list[ClaimOut]
    sentences: list[SentenceOut]
    warnings: list[str]

    _utc = field_validator("created_at", mode="before")(as_utc)


class ClaimList(BaseModel):
    total: int
    items: list[ClaimOut]
