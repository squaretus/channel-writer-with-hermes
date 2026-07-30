"""Устойчивое решение по потоку.

Это то, что не даёт агенту предлагать один и тот же поток каждую неделю: решение записано навсегда,
история решений сохраняется целиком (append-only), актуальным считается последнее."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class MailDecision(Base):
    __tablename__ = "mail_decisions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    stream_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mail_streams.id", ondelete="CASCADE"), index=True
    )
    # keep_forever | queued | unsubscribed | ignored
    decision: Mapped[str] = mapped_column(String(20))
    decided_by: Mapped[str] = mapped_column(String(10))  # owner | agent
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
