"""messages: выпиливаем мёртвый статус 'analyzed' — кодом он никогда не присваивался, строки → pending

Revision ID: 0011
Revises: 0010
"""
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE messages SET status='pending' WHERE status='analyzed'")


def downgrade() -> None:
    # Восстанавливать нечего: 'analyzed' никогда не писался кодом (мог прийти только от агента вручную).
    pass
