"""Учёт использования LLM-провайдеров: строка на каждый запрос (рабочий трафик прокси,
кнопка «Тест», quota-проба). Удаление провайдера УНОСИТ его историю (FK CASCADE, миграция 0016):
владелец решил, что статистика удалённого провайдера не нужна — иначе пересозданный провайдер
с тем же label выглядел дублем на дашборде."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class LlmUsage(Base):
    __tablename__ = "llm_usage"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("llm_providers.id", ondelete="CASCADE"), nullable=True
    )
    provider_label: Mapped[str] = mapped_column(String(100), default="")
    model: Mapped[str] = mapped_column(String(200), default="")
    source: Mapped[str] = mapped_column(String(10), default="proxy")  # proxy | test | probe
    status_code: Mapped[int] = mapped_column(Integer, default=0)  # 0 = сетевая ошибка
    streamed: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Текст ошибки: тело не-200, сетевые, in-stream ошибки (статус может быть 200 — Groq умеет
    # отдать ошибку КАДРОМ внутри уже открытого стрима). Пусто = ошибки не было.
    error_detail: Mapped[str] = mapped_column(String(500), default="")
    # Полные тела для дебага деталкой (миграция 0017). Пишутся ТОЛЬКО при ошибке (решение
    # владельца: успешные без тел — иначе БД пухнет на десятки МБ/день). Кап — в record_usage.
    request_body: Mapped[str] = mapped_column(Text, default="")
    response_body: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
