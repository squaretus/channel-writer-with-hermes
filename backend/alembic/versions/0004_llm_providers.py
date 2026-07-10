"""llm_providers table (Срез 2 — мультипровайдерный роутинг Hermes, управление из админки)

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_providers",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("base_url", sa.String(300), nullable=False),
        sa.Column("api_key", sa.String(400), nullable=False, server_default=""),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0", index=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("llm_providers")
