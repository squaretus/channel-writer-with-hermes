"""Схема витрины MCP-тулов: то, что API отдаёт странице «Инструменты»."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class McpToolOut(BaseModel):
    name: str
    category: str
    description: str
    parameters: dict  # JSON-schema входных аргументов тула (properties + required)
    last_used_at: datetime | None = None  # когда тул последний раз звали (None — ни разу)
    source: str = ""  # исходник файла тула (app/mcp/tools/<имя>.py); "" — не нашли
