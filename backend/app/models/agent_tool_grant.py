"""Гранты MCP-тулов: строка есть ТОЛЬКО когда владелец что-то поменял.

Отсутствие строки = тул включён (действует потолок из ``app/mcp/profiles.py``). Так таблица остаётся
маленькой, а семантика «БД только сужает» видна прямо в схеме: включить тул, которого нет в потолке,
физически некуда записать."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class AgentToolGrant(Base):
    __tablename__ = "agent_tool_grants"
    __table_args__ = (
        UniqueConstraint("profile", "tool", name="uq_agent_tool_grants_profile_tool"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    profile: Mapped[str] = mapped_column(String(40), index=True)
    tool: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
