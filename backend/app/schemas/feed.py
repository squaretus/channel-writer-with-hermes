"""Схемы RSS-источников. Валидация url/title — здесь (единая точка для create/update):
мусорный url в БД уронит RSS-поллер циклическими ошибками."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator


def _clean_url(v: str) -> str:
    v = v.strip()
    if not v.lower().startswith(("http://", "https://")):
        raise ValueError("url должен начинаться с http:// или https://")
    return v


class FeedCreate(BaseModel):
    url: str
    title: str = ""
    enabled: bool = True

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        return _clean_url(v)

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        return v.strip()


class FeedUpdate(BaseModel):
    url: str | None = None
    title: str | None = None
    enabled: bool | None = None

    @field_validator("url")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        return None if v is None else _clean_url(v)

    @field_validator("title")
    @classmethod
    def _title(cls, v: str | None) -> str | None:
        return None if v is None else v.strip()


class FeedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    title: str
    enabled: bool
    last_ok_at: datetime | None
    last_error: str
    created_at: datetime
