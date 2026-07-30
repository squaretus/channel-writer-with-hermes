"""Рубильник недельного разбора почты — по образцу editorial_agent_control.

Живёт в БД, а не в `.env`: это операционное решение владельца, которое меняется из админки и не
должно требовать правки конфига и рестарта контейнеров."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class MailControl(Base):
    __tablename__ = "mail_control"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    hygiene_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
