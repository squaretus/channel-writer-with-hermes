"""Research-источники постов + heartbeat listener'а (наращивается Task 3/8/9).

- research_reads: серверные квитанции прочитанных веб-статей (research receipts).
- posts.research_sources: immutable snapshot источников поста для аудитории (JSONB).
- posts.autopublish_key: идемпотентность автопубликации.

Revision ID: 0025
Revises: 0024
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_reads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("domain", sa.String(255), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("media_path", sa.Text(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_research_reads_domain", "research_reads", ["domain"])

    op.add_column(
        "posts",
        sa.Column("research_sources", postgresql.JSONB(), server_default="[]", nullable=False),
    )
    op.add_column("posts", sa.Column("autopublish_key", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_posts_autopublish_key", "posts", ["autopublish_key"])
    op.add_column("posts", sa.Column("owner_message_id", sa.String(100), nullable=True))

    op.add_column(
        "accounts",
        sa.Column("listener_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("accounts", "listener_heartbeat_at")
    op.drop_column("posts", "owner_message_id")
    op.drop_constraint("uq_posts_autopublish_key", "posts", type_="unique")
    op.drop_column("posts", "autopublish_key")
    op.drop_column("posts", "research_sources")
    op.drop_index("ix_research_reads_domain", table_name="research_reads")
    op.drop_table("research_reads")
