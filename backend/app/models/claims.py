
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

Json = JSON().with_variant(JSONB(), "postgresql")


def _id() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    headline: Mapped[str | None] = mapped_column(String(500))
    text: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(String(2048))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    mode: Mapped[str] = mapped_column(String(16))
    article_id: Mapped[str | None] = mapped_column(
        ForeignKey("articles.id"), index=True
    )
    input_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="COMPLETED")
    pipeline_version: Mapped[str] = mapped_column(String(32))
    data_mode: Mapped[str] = mapped_column(String(8))
    ml_signal: Mapped[dict] = mapped_column(Json)
    sentences: Mapped[list] = mapped_column(Json)
    warnings: Mapped[list] = mapped_column(Json)
    duration_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    claims: Mapped[list["Claim"]] = relationship(
        back_populates="analysis",
        order_by="Claim.ordinal",
        cascade="all, delete-orphan",
    )


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id"), index=True
    )

    # Initial status for a newly extracted claim.
    status: Mapped[str] = mapped_column(
        String(32), default="EXTRACTED"
    )

    ordinal: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    source_sentence: Mapped[str] = mapped_column(Text)
    sentence_index: Mapped[int] = mapped_column(Integer)
    derivation: Mapped[str] = mapped_column(String(16))
    attribution: Mapped[str | None] = mapped_column(String(300))
    unresolved_reference: Mapped[bool] = mapped_column(default=False)
    claim_type: Mapped[str] = mapped_column(String(24), index=True)
    checkability: Mapped[float] = mapped_column(Float)
    importance: Mapped[float] = mapped_column(Float)
    score_breakdown: Mapped[dict] = mapped_column(Json)
    numbers: Mapped[list] = mapped_column(Json)
    dates: Mapped[list] = mapped_column(Json)
    locations: Mapped[list] = mapped_column(Json)
    canonical: Mapped[dict] = mapped_column(Json)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    analysis: Mapped[AnalysisRun] = relationship(back_populates="claims")
    entities: Mapped[list["ClaimEntity"]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
    )


class ClaimEntity(Base):
    __tablename__ = "claim_entities"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    claim_id: Mapped[str] = mapped_column(
        ForeignKey("claims.id"), index=True
    )
    text: Mapped[str] = mapped_column(String(300))
    entity_type: Mapped[str] = mapped_column(String(24))
    title: Mapped[str | None] = mapped_column(String(100))

    claim: Mapped[Claim] = relationship(back_populates="entities")
