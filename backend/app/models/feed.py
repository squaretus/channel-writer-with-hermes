"""Модель RSS/Atom-источника новостей — управляется из админки, поллится фоновой задачей backend.

Веб-источники вроде Hacker News тоже заводятся как RSS (напр. https://hnrss.org/frontpage).
RSS-записи нормализуются в ту же таблицу messages (source_type='rss', account_id=NULL) → единая лента.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class Feed(Base):
    __tablename__ = "feeds"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    url: Mapped[str] = mapped_column(String(500), unique=True)   # URL RSS/Atom-ленты
    title: Mapped[str] = mapped_column(String(300), default="")  # отображаемое имя (или из ленты)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
