"""Поток писем: рассылка (по List-ID) или человек (по адресу). Агрегат, пересчитывается после синка."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class MailStream(Base):
    __tablename__ = "mail_streams"
    __table_args__ = (
        UniqueConstraint("account_id", "stream_key", name="uq_mail_streams_account_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mail_accounts.id", ondelete="CASCADE"), index=True
    )
    stream_key: Mapped[str] = mapped_column(String(320))
    display_name: Mapped[str] = mapped_column(String(200), default="", server_default="")
    kind: Mapped[str] = mapped_column(String(20), default="unknown", server_default="unknown")

    msg_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    unread_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    spam_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    unsubscribe_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    unsubscribe_mailto: Mapped[str | None] = mapped_column(String(320), nullable=True)
    one_click: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
