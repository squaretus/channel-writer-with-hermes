"""Title-only индексация + набор indexed_by (новости И посты).

Заменяем messages.embedded_status/embed_model на messages.indexed_by (набор ключей коллекций Qdrant,
под которыми есть актуальный индекс заголовка). Постам добавляем title (для дедупа) + indexed_by +
embedded_at — их заголовки тоже векторизуем, чтобы агент не предлагал одну новость повторно.

Revision ID: 0023
Revises: 0022
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    # messages: embedded_status/embed_model → indexed_by (набор ключей коллекций)
    op.add_column("messages", sa.Column("indexed_by", _JSONB, server_default="[]", nullable=False))
    op.drop_column("messages", "embedded_status")
    op.drop_column("messages", "embed_model")

    # posts: заголовок для дедупа + состояние индексации
    op.add_column("posts", sa.Column("title", sa.String(300), nullable=True))
    op.add_column("posts", sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("posts", sa.Column("indexed_by", _JSONB, server_default="[]", nullable=False))


def downgrade() -> None:
    op.drop_column("posts", "indexed_by")
    op.drop_column("posts", "embedded_at")
    op.drop_column("posts", "title")
    op.add_column("messages", sa.Column("embed_model", sa.String(120), nullable=True))
    op.add_column("messages", sa.Column("embedded_status", sa.String(20), nullable=True))
    op.drop_column("messages", "indexed_by")
