"""llm_usage: полные тела запроса/ответа для дебага деталкой на /usage.

Пишутся ТОЛЬКО при ошибке (network / non-200 / in-stream) — решение владельца: у успешных
запросов тел нет, иначе БД растёт на десятки МБ/день (Hermes шлёт историю + схемы тулов
в каждом запросе). Кап 200k символов — в record_usage.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llm_usage", sa.Column("request_body", sa.Text(), nullable=False, server_default=""))
    op.add_column("llm_usage", sa.Column("response_body", sa.Text(), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("llm_usage", "response_body")
    op.drop_column("llm_usage", "request_body")
