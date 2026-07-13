"""История прогонов фонового индексатора новостей (вкладка «Индексация»).

Собственная таблица-проекция (а не чтение внутренних procrastinate_jobs): одна строка на прогон
скана с доменными счётчиками — что и сколько проиндексировано, какой моделью, статус/ошибка."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class IndexingRun(Base):
    __tablename__ = "indexing_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # ok — проиндексировали батч; skipped — нет embedding-провайдера / Qdrant недоступен; error — сбой.
    status: Mapped[str] = mapped_column(String(20), default="ok")
    messages_indexed: Mapped[int] = mapped_column(Integer, default=0)  # новостей проиндексировано
    posted_reindexed: Mapped[int] = mapped_column(Integer, default=0)  # постов проиндексировано (title-only)
    chunks: Mapped[int] = mapped_column(Integer, default=0)  # всего точек залито в Qdrant
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    collection: Mapped[str | None] = mapped_column(String(160), nullable=True)
    backlog_before: Mapped[int] = mapped_column(Integer, default=0)  # сколько ждало индексации на старте
    error: Mapped[str] = mapped_column(Text, default="")
