"""Серверная квитанция успешно прочитанной веб-статьи (research receipt).

Создаётся ``read_url`` при успешном извлечении текста. Модель ссылается на квитанции по UUID
(``research_refs``), а не передаёт публичные URL — backend сам строит immutable snapshot
источников поста из этих квитанций (см. ``services/research_sources.py``)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class ResearchRead(Base):
    __tablename__ = "research_reads"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    url: Mapped[str] = mapped_column(Text)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    title: Mapped[str] = mapped_column(String(300))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_snapshot: Mapped[str] = mapped_column(Text, default="", server_default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="", server_default="")
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
