"""llm_providers: limit_requests / limit_tokens (лимиты из заголовков — для счётчика сделано/лимит)

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llm_providers", sa.Column("limit_requests", sa.Integer(), nullable=True))
    op.add_column("llm_providers", sa.Column("limit_tokens", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("llm_providers", "limit_tokens")
    op.drop_column("llm_providers", "limit_requests")
