"""Drop workspace_approvals: подтверждения опасных операций теперь нативные (Hermes clarify-кнопки),
наш token-механизм выпилен.

Revision ID: 0036
Revises: 0035
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("workspace_approvals")


def downgrade() -> None:
    op.create_table(
        "workspace_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.String(length=40), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("decision_reason", sa.Text(), server_default="", nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workspace_approvals_operation", "workspace_approvals", ["operation"])
    op.create_index("ix_workspace_approvals_payload_hash", "workspace_approvals", ["payload_hash"])
    op.create_index("ix_workspace_approvals_status", "workspace_approvals", ["status"])
    op.create_index("ix_workspace_approvals_requested_at", "workspace_approvals", ["requested_at"])
    op.create_index("ix_workspace_approvals_expires_at", "workspace_approvals", ["expires_at"])
