"""Drop editorial_agent_requests: делегированные API-прогоны редактора выпилены вместе с
mcp-editorial-delegated. Рубильник (editorial_agent_control) остаётся.

Revision ID: 0038
Revises: 0037
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("ix_editorial_agent_requests_hermes_run_id", table_name="editorial_agent_requests")
    op.drop_index("ix_editorial_agent_requests_status", table_name="editorial_agent_requests")
    op.drop_table("editorial_agent_requests")


def downgrade() -> None:
    op.create_table(
        "editorial_agent_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False),
        sa.Column("skill", sa.String(length=120), server_default="", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="queued", nullable=False),
        sa.Column("hermes_run_id", sa.String(length=100), server_default="", nullable=False),
        sa.Column("result", sa.Text(), server_default="", nullable=False),
        sa.Column("usage", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("error", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_editorial_agent_requests_status", "editorial_agent_requests", ["status"])
    op.create_index(
        "ix_editorial_agent_requests_hermes_run_id", "editorial_agent_requests", ["hermes_run_id"]
    )
