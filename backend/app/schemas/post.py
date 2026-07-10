"""Схема витрины «Публикации»: черновики и опубликованные посты со ссылками (источники + в канале)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class PostSourceOut(BaseModel):
    message_id: str
    url: str | None = None      # ссылка на новость-первоисточник
    channel: str | None = None  # название канала/ленты-источника


class PostOut(BaseModel):
    id: str
    status: str  # draft | posted | rejected | deleted | failed
    text: str
    created_at: datetime
    channel_url: str | None = None   # ссылка на пост в нашем канале (у опубликованных)
    sources: list[PostSourceOut] = []  # новости-источники (has_many, в порядке привязки)
    has_media: bool = False
    summary: str | None = None       # память агента: краткое саммари (для дедупа/нарратива)
    topics: list[str] = []           # теги (люди/компании/темы)


class PostTextUpdate(BaseModel):
    """PATCH /admin/posts/{id}: правка ТОЛЬКО текста (у опубликованных — и в канале ботом)."""

    text: str
