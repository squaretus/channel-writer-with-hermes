"""llm_usage: удаление провайдера уносит его историю запросов (FK SET NULL → CASCADE).

Решение владельца (09.07.2026): статистика удалённого провайдера не нужна. С SET NULL строки
оставались сиротами со снапшот-label — пересозданный провайдер с тем же именем выглядел
дублем карточки на дашборде «Использование». Существующие сироты подчищаются здесь же.
"""
from __future__ import annotations

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

_FK = "llm_usage_provider_id_fkey"


def upgrade() -> None:
    op.execute("DELETE FROM llm_usage WHERE provider_id IS NULL")  # сироты прежних удалений
    op.drop_constraint(_FK, "llm_usage", type_="foreignkey")
    op.create_foreign_key(
        _FK, "llm_usage", "llm_providers", ["provider_id"], ["id"], ondelete="CASCADE"
    )


def downgrade() -> None:
    op.drop_constraint(_FK, "llm_usage", type_="foreignkey")
    op.create_foreign_key(
        _FK, "llm_usage", "llm_providers", ["provider_id"], ["id"], ondelete="SET NULL"
    )
