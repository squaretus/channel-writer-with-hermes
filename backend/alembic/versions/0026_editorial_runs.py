"""Редакционные проходы агента (editorial_runs).

Рельса «один пост за проход»: `editorial_feed` открывает run, `publish_researched_post` требует его
id, успешная публикация закрывает — повторная публикация в том же проходе становится технически
невозможной, а не запрещённой фразой в промпте. Отказ run не закрывает: агент берёт следующего
кандидата. Плюс наблюдаемость: что видел, что выбрал, чем обосновал, почему отказали.

Revision ID: 0026
Revises: 0025
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

_JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "editorial_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False, server_default="news"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="selecting"),
        sa.Column("opened_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("candidates_shown", _JSONB, nullable=False, server_default="[]"),
        sa.Column("feed_shape", _JSONB, nullable=False, server_default="{}"),
        sa.Column("selected_message_ids", _JSONB, nullable=False, server_default="[]"),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("publish_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejections", _JSONB, nullable=False, server_default="[]"),
        sa.Column("outcome", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("post_id", sa.Uuid(), nullable=True),
        sa.Column("error", sa.Text(), nullable=False, server_default=""),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_editorial_runs_opened_at", "editorial_runs", ["opened_at"])
    op.create_index("ix_editorial_runs_status", "editorial_runs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_editorial_runs_status", table_name="editorial_runs")
    op.drop_index("ix_editorial_runs_opened_at", table_name="editorial_runs")
    op.drop_table("editorial_runs")
