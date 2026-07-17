"""Модель LLM-провайдера для Hermes — управляется из админки и применяется прокси без рестарта.

Все провайдеры — OpenAI-совместимые endpoint'ы (Hermes `custom`-провайдер с инлайновым api_key).
Порядок фолбэка задаёт `position` (меньше = раньше); первый включённый = primary, остальные — цепочка.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from uuid6 import uuid7

from ..database import Base

if TYPE_CHECKING:
    from .llm_provider_agent import LlmProviderAgent


class LlmProvider(Base):
    __tablename__ = "llm_providers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    label: Mapped[str] = mapped_column(String(100))
    provider_type: Mapped[str] = mapped_column(String(20), default="openai_compat")
    category: Mapped[str] = mapped_column(String(20), default="chat", index=True)
    base_url: Mapped[str] = mapped_column(String(300))
    api_key: Mapped[str] = mapped_column(String(400), default="")
    model: Mapped[str] = mapped_column(String(200))
    max_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extra_params: Mapped[dict] = mapped_column(JSONB, default=dict)

    position: Mapped[int] = mapped_column(Integer, default=0, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    reasoning_effort: Mapped[str] = mapped_column(String(20), default="off")

    status: Mapped[str] = mapped_column(String(20), default="unknown")
    status_detail: Mapped[str] = mapped_column(String(300), default="")
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    remaining_requests: Mapped[int | None] = mapped_column(Integer, nullable=True)
    remaining_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    limit_requests: Mapped[int | None] = mapped_column(Integer, nullable=True)
    limit_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    monitor_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    models_cache: Mapped[list] = mapped_column(JSONB, default=list)
    models_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    models_error: Mapped[str] = mapped_column(String(300), default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    agent_access: Mapped[list["LlmProviderAgent"]] = relationship(
        back_populates="provider",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
