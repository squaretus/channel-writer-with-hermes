"""Почтовый ящик владельца.

Пароль приложения хранится ЗАШИФРОВАННЫМ (общий сейф приложения, ключ ``APP_SECRET_KEY``). Так ящик
заводится формой в админке, без правки .env и рестарта контейнеров. Ключа нет у агентского
контейнера — расшифровать пароль он не может в принципе."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class MailAccount(Base):
    __tablename__ = "mail_accounts"
    __table_args__ = (UniqueConstraint("email", name="uq_mail_accounts_email"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    label: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320))
    imap_host: Mapped[str] = mapped_column(String(200))
    imap_port: Mapped[int] = mapped_column(Integer, default=993, server_default="993")
    provider: Mapped[str] = mapped_column(String(40), default="other", server_default="other")
    password_enc: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # {"<folder>": {"uid_next": 1234, "role": "inbox", "error": ""}} — курсор синка на папку.
    sync_state: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
