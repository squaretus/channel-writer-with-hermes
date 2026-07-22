"""Публичные формы рубильника редактора."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EditorialControlOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    enabled: bool
    reason: str
    updated_at: datetime
