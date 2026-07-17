"""Редакционный проход агента: один cron-прогон = одна строка.

Две задачи. Первая — РЕЛЬСА «один пост за проход»: успешная публикация закрывает run, следующий
`publish_researched_post` получает `run_closed`. Технически, а не «по инструкции в промпте».
Отказ (дубль/качество) run НЕ закрывает — агент вправе взять другого кандидата, иначе канал молчал
бы после первой же отбраковки.

Вторая — наблюдаемость: что агент видел, что выбрал, чем обосновал, почему отказали. До этого
разбирать «почему бот постит ерунду» можно было только по сессиям в state.db.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base

# selecting → researching → publish_attempted → published | skipped | closed
OPEN_STATES = ("selecting", "researching", "publish_attempted")


class EditorialRun(Base):
    __tablename__ = "editorial_runs"
    __table_args__ = (
        UniqueConstraint(
            "kind", "origin", "slot_started_at", name="uq_editorial_run_publication_slot"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    kind: Mapped[str] = mapped_column(String(20), default="news")  # news | retro
    origin: Mapped[str] = mapped_column(String(20), default="cron")  # cron | manual | legacy
    slot_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(20), default="selecting", index=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # что агент увидел в ленте: срез кандидатов + распределение по источникам
    candidates_shown: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    feed_shape: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    # что выбрал и чем обосновал
    selected_message_ids: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    rationale: Mapped[str] = mapped_column(Text, default="")
    publish_attempts: Mapped[int] = mapped_column(Integer, default=0)
    # почему отказали (по попыткам) + итог
    rejections: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    outcome: Mapped[str] = mapped_column(String(40), default="")
    decision: Mapped[str] = mapped_column(Text, default="")
    model_route: Mapped[str] = mapped_column(String(40), default="editorial")
    dedup_verdict: Mapped[str] = mapped_column(String(20), default="")
    research_evidence: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    # Готовый материал shadow-run: виден владельцу, но никогда не создаёт Post и не уходит в Telegram.
    shadow_preview_text: Mapped[str] = mapped_column(Text, default="", server_default="")
    shadow_preview_sources: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    shadow_preview_media_path: Mapped[str] = mapped_column(Text, default="", server_default="")
    post_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")
