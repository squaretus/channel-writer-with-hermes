"""Модель опубликованного поста (результат работы Hermes — Срез 2)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class Post(Base):
    """Пост канала. Исходные новости (has_many, может быть ни одной — свободный пост) — в post_sources."""

    __tablename__ = "posts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    lang: Mapped[str] = mapped_column(String(8), default="ru")
    text: Mapped[str] = mapped_column(Text)
    media: Mapped[list] = mapped_column(JSONB, default=list)
    target: Mapped[str] = mapped_column(String(200), default="")  # целевой канал (@name / id)
    external_id: Mapped[str | None] = mapped_column(String(100), nullable=True)  # message_id в TG (главное/текст)
    # id сообщения-картинки в TG: у короткого поста = external_id (фото+подпись), у длинного — отдельное фото-
    # сообщение, у текстового — None. Нужно, чтобы edit_post мог заменить картинку (editMessageMedia).
    photo_external_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="posted")  # posted | failed | deleted
    # Память агента: краткое саммари (1-2 фразы) и теги (люди/компании/темы, lower-case). Заполняет агент
    # в save_draft/publish; читают MCP-тулы recent_posts/find_posts — чтобы не репостить одно и то же и
    # связывать события в нарратив. summary может авто-заполниться из текста, если агент не передал.
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    topics: Mapped[list] = mapped_column(JSONB, default=list)
    # Заголовок для дедупа (title-only индексация постов в Qdrant): чтобы агент перед черновиком
    # проверял семантически, не предлагал ли уже такой материал. Ставится из заголовка главного
    # источника при создании (create_post). indexed_by — как у messages (набор ключей коллекций).
    title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    indexed_by: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
