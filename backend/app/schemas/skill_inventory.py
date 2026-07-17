from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SkillInventoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    instance: str
    ownership: str
    version: str
    source: str
    content_hash: str
    state: str
    pinned: bool
    created_at: str | None
    last_used_at: str | None
    updated_at: datetime
