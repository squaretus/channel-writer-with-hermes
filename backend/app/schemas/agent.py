"""Admin-facing Hermes agent definitions и консоль агента."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.config import HermesInstance


class AgentModeOut(BaseModel):
    """Режим работы агента. Внутри это MCP-профиль, но владельцу слово «профиль» не показываем."""

    profile: str
    label: str


class AgentDefinitionOut(BaseModel):
    key: HermesInstance
    label: str
    modes: list[AgentModeOut] = []


class AgentToolOut(BaseModel):
    name: str
    category: str
    description: str
    last_used_at: datetime | None = None
    enabled: bool = True
    reason: str = ""


class AgentToolUpdate(BaseModel):
    enabled: bool
    reason: str = ""
