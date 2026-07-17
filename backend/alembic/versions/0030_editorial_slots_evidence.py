"""Hourly editorial slots, evidence ledger and pg_trgm dedup.

Revision ID: 0030
Revises: 0029
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

_JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.add_column("research_reads", sa.Column("content_snapshot", sa.Text(), nullable=False, server_default=""))
    op.add_column("research_reads", sa.Column("content_hash", sa.String(length=64), nullable=False, server_default=""))

    op.add_column("editorial_runs", sa.Column("origin", sa.String(length=20), nullable=False, server_default="legacy"))
    op.add_column("editorial_runs", sa.Column("slot_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("editorial_runs", sa.Column("decision", sa.Text(), nullable=False, server_default=""))
    op.add_column("editorial_runs", sa.Column("model_route", sa.String(length=40), nullable=False, server_default="editorial"))
    op.add_column("editorial_runs", sa.Column("dedup_verdict", sa.String(length=20), nullable=False, server_default=""))
    op.add_column("editorial_runs", sa.Column("research_evidence", _JSONB, nullable=False, server_default="[]"))
    op.execute("UPDATE editorial_runs SET slot_started_at = opened_at WHERE slot_started_at IS NULL")
    op.alter_column("editorial_runs", "slot_started_at", nullable=False)
    op.create_index("ix_editorial_runs_slot_started_at", "editorial_runs", ["slot_started_at"])
    op.create_unique_constraint(
        "uq_editorial_run_publication_slot",
        "editorial_runs",
        ["kind", "origin", "slot_started_at"],
    )

    op.add_column("posts", sa.Column("research_evidence", _JSONB, nullable=False, server_default="[]"))
    op.add_column("posts", sa.Column("editorial_run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_posts_editorial_run_id", "posts", "editorial_runs", ["editorial_run_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint("uq_posts_editorial_run_id", "posts", ["editorial_run_id"])


def downgrade() -> None:
    op.drop_constraint("uq_posts_editorial_run_id", "posts", type_="unique")
    op.drop_constraint("fk_posts_editorial_run_id", "posts", type_="foreignkey")
    op.drop_column("posts", "editorial_run_id")
    op.drop_column("posts", "research_evidence")
    op.drop_constraint("uq_editorial_run_publication_slot", "editorial_runs", type_="unique")
    op.drop_index("ix_editorial_runs_slot_started_at", table_name="editorial_runs")
    for column in ("research_evidence", "dedup_verdict", "model_route", "decision", "slot_started_at", "origin"):
        op.drop_column("editorial_runs", column)
    op.drop_column("research_reads", "content_hash")
    op.drop_column("research_reads", "content_snapshot")
