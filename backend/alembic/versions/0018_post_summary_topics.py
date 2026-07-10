"""posts.summary + posts.topics: метаданные постов для памяти агента (дедуп + связывание событий).

summary — краткое (1-2 фразы) описание поста, topics — теги (люди/компании/темы, lower-case).
Заполняет агент в save_draft/publish; читают MCP-тулы recent_posts/find_posts — чтобы не репостить
одно и то же и связывать события в нарратив.

Revision ID: 0018
Revises: 0017
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("posts", sa.Column("summary", sa.Text(), nullable=True))
    op.add_column(
        "posts",
        sa.Column(
            "topics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("posts", "topics")
    op.drop_column("posts", "summary")
