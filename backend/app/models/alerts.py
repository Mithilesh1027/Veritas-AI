import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base

Json = JSON().with_variant(JSONB(), "postgresql")


def _id() -> str:
    return uuid.uuid4().hex


class AnalystAlert(Base):
    """Persisted alert instance for one claim and retrieval run."""

    __tablename__ = "analyst_alerts"
    __table_args__ = (
        UniqueConstraint("run_id", "fingerprint", name="uq_analyst_alert_run_fingerprint"),
        Index("ix_analyst_alerts_claim_run", "claim_id", "run_id"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("retrieval_runs.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(64))
    severity: Mapped[str] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text)
    evidence_ids: Mapped[list] = mapped_column(Json, default=list)
    state: Mapped[str] = mapped_column(String(16), default="OPEN")  # OPEN | ACKNOWLEDGED | RESOLVED
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
