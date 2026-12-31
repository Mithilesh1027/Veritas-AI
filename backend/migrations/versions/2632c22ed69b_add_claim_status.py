"""add claim processing status (legacy Phase 2 migration)

Revision ID: 2632c22ed69b
Revises: 14ee71277bb9
"""
from alembic import op
import sqlalchemy as sa


revision = "2632c22ed69b"
down_revision = "14ee71277bb9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "claims",
        sa.Column("status", sa.String(length=32), nullable=False, server_default="EXTRACTED"),
    )
    op.create_index(op.f("ix_claims_status"), "claims", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_claims_status"), table_name="claims")
    op.drop_column("claims", "status")
