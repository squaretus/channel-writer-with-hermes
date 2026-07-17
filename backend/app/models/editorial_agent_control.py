"""Общий kill switch редакционного агента."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class EditorialAgentControl(Base):
    __tablename__ = "editorial_agent_control"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

