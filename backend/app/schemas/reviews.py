from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


ReviewOutcome = Literal["SUPPORTS", "REFUTES", "INCONCLUSIVE", "CONFLICTING", "NEEDS_MORE_EVIDENCE"]


class AnalystReviewCreate(BaseModel):
    outcome: ReviewOutcome
    note: str | None = Field(default=None, max_length=5000)
    reviewer: str = Field(default="Local analyst", min_length=1, max_length=120)


class AnalystReviewOut(BaseModel):
    id: str
    claim_id: str
    run_id: str
    outcome: ReviewOutcome
    note: str | None
    reviewer: str
    created_at: datetime


class AnalystReviewList(BaseModel):
    claim_id: str
    run_id: str
    items: list[AnalystReviewOut]


class QueueAssignment(BaseModel):
    reviewer: str = Field(min_length=1, max_length=120)


class QueueResolution(BaseModel):
    reviewer: str = Field(min_length=1, max_length=120)
    decision: Literal["confirm", "override", "dismiss", "escalate"]
    notes: str = Field(default="", max_length=5000)
    new_verdict: Literal["SUPPORTS", "REFUTES", "INCONCLUSIVE", "CONFLICTING"] | None = None
