"""Аудит запросов личного Hermes к отдельному редакционному Hermes."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class EditorialAgentRequest(Base):
    __tablename__ = "editorial_agent_requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    mode: Mapped[str] = mapped_column(String(20))  # research | draft | task
    instruction: Mapped[str] = mapped_column(Text)
    skill: Mapped[str] = mapped_column(String(120), default="", server_default="")
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    hermes_run_id: Mapped[str] = mapped_column(String(100), default="", index=True)
    result: Mapped[str] = mapped_column(Text, default="")
    usage: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
