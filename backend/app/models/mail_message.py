"""Письмо. Тело может быть NULL: заголовки синкаются за всю историю сразу, тела — фоновыми пачками."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class MailMessage(Base):
    __tablename__ = "mail_messages"
    __table_args__ = (UniqueConstraint("hash", name="uq_mail_messages_hash"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mail_accounts.id", ondelete="CASCADE"), index=True
    )
    folder: Mapped[str] = mapped_column(String(200))
    folder_role: Mapped[str] = mapped_column(String(20), default="other", server_default="other")
    uid: Mapped[str] = mapped_column(String(40))

    message_id: Mapped[str] = mapped_column(String(400))
    in_reply_to: Mapped[str] = mapped_column(String(400), default="", server_default="")
    references: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    thread_key: Mapped[str] = mapped_column(String(400), default="", server_default="", index=True)

    from_addr: Mapped[str] = mapped_column(String(320), default="", server_default="")
    from_name: Mapped[str] = mapped_column(String(200), default="", server_default="")
    to_addrs: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    subject: Mapped[str] = mapped_column(String(500), default="", server_default="")
    date_sent: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    snippet: Mapped[str] = mapped_column(Text, default="", server_default="")
    body_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    has_attachments: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    attachments: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")

    list_id: Mapped[str] = mapped_column(String(200), default="", server_default="")
    list_unsubscribe: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    list_unsubscribe_mailto: Mapped[str | None] = mapped_column(String(320), nullable=True)
    one_click: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    seen: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    stream_key: Mapped[str] = mapped_column(String(320), default="", server_default="")
    hash: Mapped[str] = mapped_column(String(64))

    indexed_by: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
