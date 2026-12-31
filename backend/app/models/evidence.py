import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.claims import Json


def _id() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Source(Base):
    """A publisher/domain seen in retrieved evidence (one row per domain)."""
    __tablename__ = "sources"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    domain: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(300))
    domain_category: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RetrievalRun(Base):
    __tablename__ = "retrieval_runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    status: Mapped[str] = mapped_column(String(12))  # COMPLETED | PARTIAL | FAILED
    data_mode: Mapped[str] = mapped_column(String(8))
    search_provider: Mapped[str] = mapped_column(String(40))
    factcheck_provider: Mapped[str] = mapped_column(String(40))
    queries: Mapped[list] = mapped_column(Json)
    factcheck: Mapped[dict] = mapped_column(Json)
    notices: Mapped[list] = mapped_column(Json)
    duration_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="run", cascade="all, delete-orphan", order_by="Evidence.position")


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("run_id", "item_key", name="uq_evidence_run_item"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("retrieval_runs.id"), index=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    item_key: Mapped[str] = mapped_column(String(2200))
    kind: Mapped[str] = mapped_column(String(12))  # WEB | NEWS | FACT_CHECK
    provider: Mapped[str] = mapped_column(String(40))
    is_demo: Mapped[bool] = mapped_column(Boolean)
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(String(2048))
    domain: Mapped[str | None] = mapped_column(String(255))
    publisher: Mapped[str | None] = mapped_column(String(300))
    snippet: Mapped[str] = mapped_column(Text)
    article_text: Mapped[str | None] = mapped_column(Text)
    article_title: Mapped[str | None] = mapped_column(String(500))
    article_fetched_url: Mapped[str | None] = mapped_column(String(2048))
    article_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    date_precision: Mapped[str | None] = mapped_column(String(10))
    date_source: Mapped[str | None] = mapped_column(String(10))
    domain_category: Mapped[str] = mapped_column(String(16))
    source_type: Mapped[str] = mapped_column(String(16))
    source_type_basis: Mapped[str] = mapped_column(String(200))
    # Stance is NOT decided in Phase 3; evidence analysis (Phase 4) fills these in.
    relationship_: Mapped[str] = mapped_column("relationship", String(12), default="UNASSESSED")
    relevance: Mapped[float | None] = mapped_column(Float)
    retrieved_via: Mapped[list] = mapped_column(Json)
    duplicate_of_id: Mapped[str | None] = mapped_column(String(32))
    duplicate_similarity: Mapped[float | None] = mapped_column(Float)
    duplicate_reason: Mapped[str | None] = mapped_column(String(24))
    factcheck: Mapped[dict | None] = mapped_column(Json)
    provider_extra: Mapped[dict] = mapped_column(Json)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    run: Mapped[RetrievalRun] = relationship(back_populates="evidence")
