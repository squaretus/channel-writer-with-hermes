"""Схемы экрана «Персона» (SOUL.md агента) + история версий/откат."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class SoulOut(BaseModel):
    content: str = ""
    char_count: int = 0
    cap: int = 0
    unavailable: bool = False


class SoulUpdate(BaseModel):
    content: str


class SoulVersionItem(BaseModel):
    id: str
    author: str          # owner | agent
    note: str | None = None
    char_count: int
    created_at: datetime


class SoulVersionsOut(BaseModel):
    versions: list[SoulVersionItem] = []


class SoulVersionDetail(SoulVersionItem):
    content: str
