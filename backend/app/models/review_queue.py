import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base

Json = JSON().with_variant(JSONB(), "postgresql")


def _id() -> str:
    return uuid.uuid4().hex


class AnalystQueueTask(Base):
    """Persistent review-queue task for one saved claim and evidence run."""

    __tablename__ = "analyst_queue_tasks"
    __table_args__ = (
        UniqueConstraint("run_id", "fingerprint", name="uq_analyst_queue_run_fingerprint"),
        Index("ix_analyst_queue_claim_run", "claim_id", "run_id"),
        Index("ix_analyst_queue_status_priority", "status", "priority"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("retrieval_runs.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    reasons: Mapped[list] = mapped_column(Json, default=list)
    priority: Mapped[int] = mapped_column(Integer, default=50)
    status: Mapped[str] = mapped_column(String(16), default="PENDING")  # PENDING | ASSIGNED | RESOLVED
    assignee: Mapped[str | None] = mapped_column(String(120))
    decision: Mapped[str | None] = mapped_column(String(24))
    new_verdict: Mapped[str | None] = mapped_column(String(24))
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
