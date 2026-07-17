"""Модель опубликованного поста (результат работы Hermes — Срез 2)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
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
    target: Mapped[str] = mapped_column(String(200), default="")
    external_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    photo_external_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="posted")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    topics: Mapped[list] = mapped_column(JSONB, default=list)
    title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    research_sources: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    research_evidence: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    editorial_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("editorial_runs.id", ondelete="SET NULL"), unique=True, nullable=True
    )
    autopublish_key: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    owner_message_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    indexed_by: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
