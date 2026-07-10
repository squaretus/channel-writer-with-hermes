"""llm_providers: поля статуса/квоты для quota-монитора и quota-aware роутинга

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llm_providers", sa.Column("status", sa.String(20), nullable=False, server_default="unknown"))
    op.add_column("llm_providers", sa.Column("status_detail", sa.String(300), nullable=False, server_default=""))
    op.add_column("llm_providers", sa.Column("cooldown_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("llm_providers", sa.Column("remaining_requests", sa.Integer(), nullable=True))
    op.add_column("llm_providers", sa.Column("remaining_tokens", sa.Integer(), nullable=True))
    op.add_column("llm_providers", sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("llm_providers", sa.Column("monitor_enabled", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    for col in ("monitor_enabled", "checked_at", "remaining_tokens", "remaining_requests",
                "cooldown_until", "status_detail", "status"):
        op.drop_column("llm_providers", col)
