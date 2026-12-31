from datetime import datetime

from pydantic import BaseModel, Field


class WatchCreate(BaseModel):
    claim_id: str = Field(min_length=1, max_length=32)
    interval_minutes: int = Field(default=1440, ge=15, le=10080)


class WatchOut(BaseModel):
    claim_id: str
    claim_text: str
    enabled: bool
    interval_minutes: int
    next_check_at: datetime
    last_checked_at: datetime | None
    last_run_id: str | None
    last_error: str | None


class WatchList(BaseModel):
    items: list[WatchOut]
