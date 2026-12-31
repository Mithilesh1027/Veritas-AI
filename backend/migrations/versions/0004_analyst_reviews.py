"""persist analyst review decisions

Revision ID: 0004_analyst_reviews
Revises: 0003_claim_status
"""
from alembic import op
import sqlalchemy as sa


revision = "0004_analyst_reviews"
down_revision = "0003_claim_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analyst_reviews",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("claim_id", sa.String(length=32), nullable=False),
        sa.Column("run_id", sa.String(length=32), nullable=False),
        sa.Column("reviewer", sa.String(length=120), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["retrieval_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analyst_reviews_claim_id", "analyst_reviews", ["claim_id"])
    op.create_index("ix_analyst_reviews_run_id", "analyst_reviews", ["run_id"])
    op.create_index("ix_analyst_reviews_created_at", "analyst_reviews", ["created_at"])
    op.create_index("ix_analyst_reviews_claim_run", "analyst_reviews", ["claim_id", "run_id"])


def downgrade() -> None:
    op.drop_index("ix_analyst_reviews_claim_run", table_name="analyst_reviews")
    op.drop_index("ix_analyst_reviews_created_at", table_name="analyst_reviews")
    op.drop_index("ix_analyst_reviews_run_id", table_name="analyst_reviews")
    op.drop_index("ix_analyst_reviews_claim_id", table_name="analyst_reviews")
    op.drop_table("analyst_reviews")
