"""Модель LLM-провайдера для Hermes — управляется из админки, применяется синк-циклом без рестарта.

Все провайдеры — OpenAI-совместимые endpoint'ы (Hermes `custom`-провайдер с инлайновым api_key).
Порядок фолбэка задаёт `position` (меньше = раньше); первый включённый = primary, остальные — цепочка.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class LlmProvider(Base):
    __tablename__ = "llm_providers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    label: Mapped[str] = mapped_column(String(100))              # «Gemini», «OpenRouter», «Groq»
    # Тип из реестра services/provider_types.py (gemini|openrouter|groq|opencode|ollama|openai_compat):
    # определяет base_url, нужен ли ключ, token_param и способ листинга моделей. Immutable после создания.
    provider_type: Mapped[str] = mapped_column(String(20), default="openai_compat")
    # Вкладка провайдера: chat (текстовые) | embedding | speech (распознавание речи). Один реальный
    # провайдер (креды) может быть несколькими строками — по одной на категорию. Immutable после создания.
    # Чат-цепочка/agent-config и quota-пробы видят только chat; embedding/speech — только управление.
    category: Mapped[str] = mapped_column(String(20), default="chat", index=True)
    base_url: Mapped[str] = mapped_column(String(300))           # OpenAI-совместимый /v1
    api_key: Mapped[str] = mapped_column(String(400), default="")  # ключ (в БД; админка локальна)
    model: Mapped[str] = mapped_column(String(200))             # id модели у провайдера
    max_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)  # output-cap (у Groq нужен)
    # Доп-параметры тела каждого chat/completions (только openai_compat); служебные ключи запрещены.
    extra_params: Mapped[dict] = mapped_column(JSONB, default=dict)

    position: Mapped[int] = mapped_column(Integer, default=0, index=True)   # порядок фолбэка
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # Управление reasoning для прокси: off (не слать) | none | low | medium | high.
    reasoning_effort: Mapped[str] = mapped_column(String(20), default="off")

    # Статус/квота (quota-монитор). status: unknown|ok|limited|error. cooldown_until — до когда лимитирован.
    status: Mapped[str] = mapped_column(String(20), default="unknown")
    status_detail: Mapped[str] = mapped_column(String(300), default="")
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    remaining_requests: Mapped[int | None] = mapped_column(Integer, nullable=True)  # Groq: остаток запросов
    remaining_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)    # Groq: остаток токенов
    limit_requests: Mapped[int | None] = mapped_column(Integer, nullable=True)      # Groq: лимит запросов
    limit_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)        # Groq: лимит токенов
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    monitor_enabled: Mapped[bool] = mapped_column(Boolean, default=True)  # опрашивать ли этого провайдера

    # Кэш листинга моделей (список {id, free}) в БД: модалка показывает его мгновенно, обновляет в фоне.
    models_cache: Mapped[list] = mapped_column(JSONB, default=list)
    models_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    models_error: Mapped[str] = mapped_column(String(300), default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
