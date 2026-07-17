"""Trusted one-shot editorial image receipts.

Revision ID: 0032
Revises: 0031
"""

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "editorial_image_receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("editorial_run_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="generating", nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("prompt_hash", sa.String(length=64), nullable=False),
        sa.Column("aspect_ratio", sa.String(length=10), nullable=False),
        sa.Column("provider", sa.String(length=80), server_default="", nullable=False),
        sa.Column("model", sa.String(length=120), server_default="", nullable=False),
        sa.Column("media_path", sa.Text(), server_default="", nullable=False),
        sa.Column("content_hash", sa.String(length=64), server_default="", nullable=False),
        sa.Column("error", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["editorial_run_id"], ["editorial_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_editorial_image_receipts_editorial_run_id",
        "editorial_image_receipts",
        ["editorial_run_id"],
        unique=True,
    )
    op.create_index(
        "ix_editorial_image_receipts_status",
        "editorial_image_receipts",
        ["status"],
    )


def downgrade() -> None:
    op.drop_table("editorial_image_receipts")
