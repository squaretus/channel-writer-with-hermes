"""Admin-facing Hermes agent definitions."""
from __future__ import annotations

from pydantic import BaseModel

from app.config import HermesInstance


class AgentDefinitionOut(BaseModel):
    key: HermesInstance
    label: str
