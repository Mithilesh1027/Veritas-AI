"""cache user-requested full text for retrieved evidence

Revision ID: 0006_evidence_article_text
Revises: 0005_analyst_alerts
"""
from alembic import op
import sqlalchemy as sa


revision = "0006_evidence_article_text"
down_revision = "0005_analyst_alerts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("evidence", sa.Column("article_text", sa.Text(), nullable=True))
    op.add_column("evidence", sa.Column("article_title", sa.String(length=500), nullable=True))
    op.add_column("evidence", sa.Column("article_fetched_url", sa.String(length=2048), nullable=True))
    op.add_column("evidence", sa.Column("article_fetched_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("evidence", "article_fetched_at")
    op.drop_column("evidence", "article_fetched_url")
    op.drop_column("evidence", "article_title")
    op.drop_column("evidence", "article_text")
