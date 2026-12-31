"""persist analyst alert history and state

Revision ID: 0005_analyst_alerts
Revises: 0004_analyst_reviews
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0005_analyst_alerts"
down_revision = "0004_analyst_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analyst_alerts",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("claim_id", sa.String(length=32), nullable=False),
        sa.Column("run_id", sa.String(length=32), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("evidence_ids", sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["retrieval_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "fingerprint", name="uq_analyst_alert_run_fingerprint"),
    )
    op.create_index("ix_analyst_alerts_claim_id", "analyst_alerts", ["claim_id"])
    op.create_index("ix_analyst_alerts_run_id", "analyst_alerts", ["run_id"])
    op.create_index("ix_analyst_alerts_claim_run", "analyst_alerts", ["claim_id", "run_id"])
    op.create_index("ix_analyst_alerts_last_seen_at", "analyst_alerts", ["last_seen_at"])


def downgrade() -> None:
    op.drop_index("ix_analyst_alerts_last_seen_at", table_name="analyst_alerts")
    op.drop_index("ix_analyst_alerts_claim_run", table_name="analyst_alerts")
    op.drop_index("ix_analyst_alerts_run_id", table_name="analyst_alerts")
    op.drop_index("ix_analyst_alerts_claim_id", table_name="analyst_alerts")
    op.drop_table("analyst_alerts")
