"""Persist safe shadow-publish previews on editorial runs.

Revision ID: 0034
Revises: 0033
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "editorial_runs",
        sa.Column("shadow_preview_text", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "editorial_runs",
        sa.Column(
            "shadow_preview_sources",
            postgresql.JSONB(),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column(
        "editorial_runs",
        sa.Column("shadow_preview_media_path", sa.Text(), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("editorial_runs", "shadow_preview_media_path")
    op.drop_column("editorial_runs", "shadow_preview_sources")
    op.drop_column("editorial_runs", "shadow_preview_text")
