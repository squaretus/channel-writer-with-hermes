"""Модель полученного сообщения из канала (новость в очереди на разбор)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    # account_id nullable: TG-новости привязаны к аккаунту, RSS/веб — нет (source_type='rss').
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True, nullable=True
    )
    source_type: Mapped[str] = mapped_column(String(10), default="tg", index=True)  # tg | rss

    channel_key: Mapped[str] = mapped_column(String(200), index=True)  # source: tg:<username|id> | rss:<host>
    channel_title: Mapped[str] = mapped_column(String(300))
    title: Mapped[str] = mapped_column(String(300))
    text: Mapped[str] = mapped_column(Text)  # plain (превью + дедуп)
    html: Mapped[str] = mapped_column(Text, default="")  # форматированный HTML (детальный просмотр)
    url: Mapped[str] = mapped_column(String(500))
    media: Mapped[list] = mapped_column(JSONB, default=list)  # [{type, src?, tg?}] — фото/видео-превью
    hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    # pending → rejected | posted; archived — старьё для ретро-постов (archive_stale)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)

    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Векторизация для RAG-поиска/дедупа (фоновый индексатор, app/tasks/indexing.py; title-only).
    # indexed_by — НАБОР ключей коллекций (provider_type:model), под которыми есть актуальный индекс
    # заголовка. «Нужно (пере)индексировать» = текущего ключа НЕТ в наборе → смена модели туда-обратно
    # не дублирует работу. embedded_at — когда последний раз индексировали (инфо).
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    indexed_by: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
