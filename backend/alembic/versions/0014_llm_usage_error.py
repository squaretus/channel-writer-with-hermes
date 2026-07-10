"""llm_usage.error_detail: текст ошибки провайдера (не-200 тело, сетевые, in-stream ошибки).

Механизм видимости ошибок Hermes: раньше тело ошибки жило только в логах контейнеров и в
status_detail провайдера (перетирается следующим ответом) — теперь каждая ошибка остаётся
строкой учёта и видна на дашборде «Использование».
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "llm_usage",
        sa.Column("error_detail", sa.String(500), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("llm_usage", "error_detail")
