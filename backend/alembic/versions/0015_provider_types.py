"""llm_providers.provider_type + extra_params: контролируемые ТИПЫ провайдеров.

Провайдер добавляется выбором типа из реестра (services/provider_types.py), а не свободным
base_url: у типа заведомо известны base_url, нужен ли ключ и параметр output-капа
(OpenCode/Groq → max_completion_tokens). extra_params — JSON доп-параметров тела запроса
(только openai_compat, напр. LiteLLM). Backfill типов существующих строк — эвристикой по
base_url (инлайн-копия infer_type: миграции не импортируют app-код).
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

# (SQL-условие по base_url, тип) — порядок важен, первое совпадение выигрывает.
_BACKFILL = (
    ("base_url ILIKE '%groq.com%'", "groq"),
    ("base_url ILIKE '%openrouter%'", "openrouter"),
    ("base_url ILIKE '%googleapis.com%' OR base_url ILIKE '%google%'", "gemini"),
    ("base_url ILIKE '%opencode.ai%'", "opencode"),
    # порт без двоеточия: «:11434» в сырой строке op.execute SQLAlchemy принял бы за bind-параметр
    ("base_url ILIKE '%11434%' OR base_url ILIKE '%ollama%'", "ollama"),
)


def upgrade() -> None:
    op.add_column(
        "llm_providers",
        sa.Column("provider_type", sa.String(20), nullable=False, server_default="openai_compat"),
    )
    op.add_column(
        "llm_providers",
        sa.Column("extra_params", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    for cond, type_id in _BACKFILL:
        op.execute(
            f"UPDATE llm_providers SET provider_type = '{type_id}' "
            f"WHERE provider_type = 'openai_compat' AND ({cond})"
        )


def downgrade() -> None:
    op.drop_column("llm_providers", "extra_params")
    op.drop_column("llm_providers", "provider_type")
