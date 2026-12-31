"""add public claim id (legacy Phase 2 migration)

Revision ID: 14ee71277bb9
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa


revision = "14ee71277bb9"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("claims", sa.Column("public_id", sa.String(length=20), nullable=True))
    claims = sa.table(
        "claims",
        sa.column("id", sa.String(length=32)),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("public_id", sa.String(length=20)),
    )
    bind = op.get_bind()
    rows = bind.execute(sa.select(claims.c.id).order_by(claims.c.created_at, claims.c.id))
    for index, row in enumerate(rows, start=1):
        bind.execute(
            claims.update().where(claims.c.id == row.id).values(public_id=f"CLM-{index:05d}")
        )
    op.create_index(op.f("ix_claims_public_id"), "claims", ["public_id"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_claims_public_id"), table_name="claims")
    op.drop_column("claims", "public_id")
