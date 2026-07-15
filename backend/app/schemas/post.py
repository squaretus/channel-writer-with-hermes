"""Схема витрины «Публикации»: черновики и опубликованные посты со ссылками (источники + в канале)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class PostSourceOut(BaseModel):
    message_id: str
    url: str | None = None
    channel: str | None = None


class PostOut(BaseModel):
    id: str
    status: str
    text: str
    created_at: datetime
    channel_url: str | None = None
    sources: list[PostSourceOut] = []
    has_media: bool = False
    summary: str | None = None
    topics: list[str] = []
    research_sources: list[dict] = []


class PostTextUpdate(BaseModel):
    """PATCH /admin/posts/{id}: правка ТОЛЬКО текста (у опубликованных — и в канале ботом)."""

    text: str
