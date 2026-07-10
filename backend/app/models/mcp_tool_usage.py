"""Учёт использования MCP-тулов: когда тул последний раз дёргали (витрина «Инструменты» — актуальность).

Ключ — имя тула (натуральный ключ, без суррогатного UUID: таблица без связей, upsert по имени).
Пишет процесс mcp на каждый вызов тула; читает витрина в backend."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class McpToolUsage(Base):
    __tablename__ = "mcp_tool_usage"

    name: Mapped[str] = mapped_column(String(100), primary_key=True)  # имя тула
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
