"""Модель личного TG-аккаунта (источник новостей)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    label: Mapped[str] = mapped_column(String(200))
    bundle_dir: Mapped[str] = mapped_column(String(500))
    account_ref: Mapped[str] = mapped_column(String(100))
    use_proxy: Mapped[bool] = mapped_column(Boolean, default=False)
    proxy_type: Mapped[str] = mapped_column(String(20), default="")

    status: Mapped[str] = mapped_column(String(20), default="offline")
    last_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    tg_user_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    tg_username: Mapped[str | None] = mapped_column(String(100), nullable=True)

    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    # Флаг ручного форса переподключения (кнопка в админке): API-процесс ставит время,
    # listener считывает, гасит свой backoff и переподнимает сессию, затем обнуляет.
    reconnect_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Heartbeat listener'а: обновляется каждый reconcile-цикл. API считает аккаунт живым только при
    # свежем heartbeat — иначе сохранённый online/reconnecting в БД показывается как offline.
    listener_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
