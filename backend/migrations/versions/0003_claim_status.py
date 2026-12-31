"""add claim review status

Revision ID: 0003_claim_status
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa


revision = "0003_claim_status"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "status" not in {column["name"] for column in inspector.get_columns("claims")}:
        op.add_column(
            "claims",
            sa.Column(
                "status",
                sa.String(length=32),
                nullable=False,
                server_default="EXTRACTED",
            ),
        )
    if "ix_claims_status" not in {index["name"] for index in inspector.get_indexes("claims")}:
        op.create_index(op.f("ix_claims_status"), "claims", ["status"], unique=False)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "ix_claims_status" in {index["name"] for index in inspector.get_indexes("claims")}:
        op.drop_index("ix_claims_status", table_name="claims")
    if "status" in {column["name"] for column in inspector.get_columns("claims")}:
        op.drop_column("claims", "status")
