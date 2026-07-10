"""Pydantic-схемы сообщений."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID | None = None
    source_type: str = "tg"
    channel_key: str
    channel_title: str
    title: str
    text: str
    html: str = ""
    url: str
    media: list = []
    status: str
    received_at: datetime
    created_at: datetime

    @field_validator("media", mode="before")
    @classmethod
    def _coerce_media(cls, v):
        # Старые строки могли хранить {} (dict) — приводим к списку.
        return v if isinstance(v, list) else []


class MessageStatusUpdate(BaseModel):
    """PATCH /admin/messages/{id}: inline-смена статуса из ленты.
    Валидация значения — в сервисе (единая точка с MCP set_status: VALID_STATUSES)."""

    status: str
