"""llm_providers: category (chat|embedding) + кэш списка моделей.

category делит провайдеров на вкладки «Чат»/«Эмбеддинг» (один реальный провайдер = две строки, по
одной на категорию; чат-цепочка/agent-config видят только chat). models_cache/models_fetched_at/
models_error — кэш листинга моделей в БД: модалка провайдера показывает кэш мгновенно, а обновляет его
в фоне (вместо inline-перезапроса по сети при каждом открытии).

Revision ID: 0020
Revises: 0019
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # существующие строки бэкфилл в chat через server_default — отдельный UPDATE не нужен
    op.add_column(
        "llm_providers",
        sa.Column("category", sa.String(20), nullable=False, server_default="chat"),
    )
    op.add_column(
        "llm_providers",
        sa.Column(
            "models_cache",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )
    op.add_column(
        "llm_providers",
        sa.Column("models_fetched_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "llm_providers",
        sa.Column("models_error", sa.String(300), nullable=False, server_default=""),
    )
    op.create_index("ix_llm_providers_category", "llm_providers", ["category"])


def downgrade() -> None:
    op.drop_index("ix_llm_providers_category", table_name="llm_providers")
    op.drop_column("llm_providers", "models_error")
    op.drop_column("llm_providers", "models_fetched_at")
    op.drop_column("llm_providers", "models_cache")
    op.drop_column("llm_providers", "category")
