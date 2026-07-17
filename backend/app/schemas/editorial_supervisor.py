"""Публичные формы supervisory bridge."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


EditorialRequestMode = Literal["research", "draft", "task"]


class EditorialAgentRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    mode: EditorialRequestMode
    instruction: str
    skill: str
    status: str
    hermes_run_id: str
    result: str
    usage: dict
    error: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class EditorialControlOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    enabled: bool
    reason: str
    updated_at: datetime


class EditorialRequestCreate(BaseModel):
    instruction: str = Field(min_length=3, max_length=12_000)
    mode: EditorialRequestMode = "research"
    skill: str = Field(default="", max_length=120)
