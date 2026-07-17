"""Версии SOUL.md (персоны Hermes) — для истории и отката на экране «Персона».

Активный SOUL — файл на общем томе (его правят владелец из веба и агент MCP-тулом edit_soul,
hermes грузит его в системный промпт). При каждой записи сюда пишется снимок (кто/когда) —
владелец может откатиться на любую прошлую версию.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class SoulVersion(Base):
    __tablename__ = "soul_versions"
    __table_args__ = (Index("ix_soul_versions_instance_created", "instance", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    instance: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    char_count: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
