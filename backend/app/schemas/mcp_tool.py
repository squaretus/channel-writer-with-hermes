"""Схема витрины MCP-тулов: то, что API отдаёт странице «Инструменты»."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class McpToolOut(BaseModel):
    name: str
    category: str
    description: str
    parameters: dict
    last_used_at: datetime | None = None
    source: str = ""
    profiles: list[str] = []
