"""llm_providers.reasoning_effort (per-provider управление reasoning для прокси)

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # off = не слать reasoning (не-reasoning модели); none|low|medium|high — для reasoning-моделей.
    op.add_column("llm_providers",
                  sa.Column("reasoning_effort", sa.String(20), nullable=False, server_default="off"))


def downgrade() -> None:
    op.drop_column("llm_providers", "reasoning_effort")
