"""persist reviewer queue tasks and resolutions

Revision ID: 0008_persistent_review_queue
Revises: 0007_persistent_monitoring
"""
from alembic import op
import sqlalchemy as sa


revision = "0008_persistent_review_queue"
down_revision = "0007_persistent_monitoring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analyst_queue_tasks",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("claim_id", sa.String(length=32), nullable=False),
        sa.Column("run_id", sa.String(length=32), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("assignee", sa.String(length=120), nullable=True),
        sa.Column("decision", sa.String(length=24), nullable=True),
        sa.Column("new_verdict", sa.String(length=24), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["retrieval_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "fingerprint", name="uq_analyst_queue_run_fingerprint"),
    )
    op.create_index("ix_analyst_queue_tasks_claim_id", "analyst_queue_tasks", ["claim_id"])
    op.create_index("ix_analyst_queue_tasks_run_id", "analyst_queue_tasks", ["run_id"])
    op.create_index("ix_analyst_queue_tasks_created_at", "analyst_queue_tasks", ["created_at"])
    op.create_index("ix_analyst_queue_claim_run", "analyst_queue_tasks", ["claim_id", "run_id"])
    op.create_index("ix_analyst_queue_status_priority", "analyst_queue_tasks", ["status", "priority"])


def downgrade() -> None:
    op.drop_index("ix_analyst_queue_status_priority", table_name="analyst_queue_tasks")
    op.drop_index("ix_analyst_queue_claim_run", table_name="analyst_queue_tasks")
    op.drop_index("ix_analyst_queue_tasks_created_at", table_name="analyst_queue_tasks")
    op.drop_index("ix_analyst_queue_tasks_run_id", table_name="analyst_queue_tasks")
    op.drop_index("ix_analyst_queue_tasks_claim_id", table_name="analyst_queue_tasks")
    op.drop_table("analyst_queue_tasks")
