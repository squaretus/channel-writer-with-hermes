"""Векторизация новостей: поля индексации в messages + таблица истории indexing_runs.

messages.embedded_at/embedded_status/embed_model — состояние индексации новости (фоновый воркер
скана в Qdrant). indexing_runs — доменная история прогонов индексатора для вкладки «Индексация»
(своя проекция, а не чтение внутренних procrastinate_jobs). Схема очереди Procrastinate — в отдельной
миграции 0022 (раньше её накатывал сам воркер, перенесли в Alembic для воспроизводимости).
Примечание: embedded_status/embed_model далее заменены на набор indexed_by в миграции 0023 (title-only,
индексация и новостей, и постов).

Revision ID: 0021
Revises: 0020
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # существующие новости остаются с embedded_at=NULL → фоновый индексатор подхватит их (бэкфилл)
    op.add_column("messages", sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("messages", sa.Column("embedded_status", sa.String(20), nullable=True))
    op.add_column("messages", sa.Column("embed_model", sa.String(120), nullable=True))
    op.create_index("ix_messages_embedded_at", "messages", ["embedded_at"])

    op.create_table(
        "indexing_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ok"),
        sa.Column("messages_indexed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("posted_reindexed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("model", sa.String(120), nullable=True),
        sa.Column("collection", sa.String(160), nullable=True),
        sa.Column("backlog_before", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_indexing_runs_started_at", "indexing_runs", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_indexing_runs_started_at", table_name="indexing_runs")
    op.drop_table("indexing_runs")
    op.drop_index("ix_messages_embedded_at", table_name="messages")
    op.drop_column("messages", "embed_model")
    op.drop_column("messages", "embedded_status")
    op.drop_column("messages", "embedded_at")
