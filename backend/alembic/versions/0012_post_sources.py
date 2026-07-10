"""post_sources: источники поста has_many (пост может опираться на несколько новостей) + дроп posts.message_id

Revision ID: 0012
Revises: 0011
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "post_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "post_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.UniqueConstraint("post_id", "message_id", name="uq_post_sources_post_message"),
    )
    op.create_index("ix_post_sources_post_id", "post_sources", ["post_id"])
    op.create_index("ix_post_sources_message_id", "post_sources", ["message_id"])

    # Бэкфилл существующей 1:1-связи. id генерим uuid7 в Python (правило проекта: UUIDv7 app-side;
    # порядок id несёт смысл «первый источник — главный»).
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, message_id FROM posts WHERE message_id IS NOT NULL")
    ).fetchall()
    if rows:
        from uuid6 import uuid7

        bind.execute(
            sa.text("INSERT INTO post_sources (id, post_id, message_id) VALUES (:id, :pid, :mid)"),
            [{"id": str(uuid7()), "pid": str(r[0]), "mid": str(r[1])} for r in rows],
        )

    # FK и индекс колонки падают вместе с ней.
    op.drop_column("posts", "message_id")


def downgrade() -> None:
    op.add_column(
        "posts",
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_posts_message_id", "posts", ["message_id"])
    # Возвращаем ПЕРВЫЙ источник (min id в post_sources — uuid7 монотонен = порядок вставки).
    op.execute(
        """UPDATE posts p SET message_id = s.message_id FROM (
            SELECT DISTINCT ON (post_id) post_id, message_id FROM post_sources ORDER BY post_id, id
        ) s WHERE s.post_id = p.id"""
    )
    op.drop_table("post_sources")
