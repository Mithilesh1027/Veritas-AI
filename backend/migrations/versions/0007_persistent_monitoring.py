"""persist opt-in evidence monitoring schedules

Revision ID: 0007_persistent_monitoring
Revises: 0006_evidence_article_text
"""
from alembic import op
import sqlalchemy as sa


revision = "0007_persistent_monitoring"
down_revision = "0006_evidence_article_text"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "monitoring_watchlist",
        sa.Column("claim_id", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("interval_minutes", sa.Integer(), nullable=False),
        sa.Column("next_check_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_id", sa.String(length=32), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["last_run_id"], ["retrieval_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("claim_id"),
    )
    op.create_index("ix_monitoring_watchlist_next_check_at", "monitoring_watchlist", ["next_check_at"])


def downgrade() -> None:
    op.drop_index("ix_monitoring_watchlist_next_check_at", table_name="monitoring_watchlist")
    op.drop_table("monitoring_watchlist")
