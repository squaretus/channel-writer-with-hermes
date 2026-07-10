"""Схемы «Админ-чата»: сессии Hermes (TG-диалог + cron-прогоны) и сообщения-баблы.
Источник — SQLite state.db Hermes (services/hermes_chat), не наша БД."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ChatSession(BaseModel):
    id: str
    source: str  # telegram | cron | ...
    user_id: str | None
    chat_id: str | None
    chat_type: str | None  # dm | group | None (cron)
    display_name: str | None
    title: str | None
    model: str | None
    started_at: datetime
    ended_at: datetime | None
    message_count: int


class ChatToolCall(BaseModel):
    name: str
    arguments: str  # JSON-строка как есть — фронт показывает в CodeBlock


class ChatMessage(BaseModel):
    id: int
    role: str  # user | assistant | tool
    content: str
    tool_name: str | None
    tool_calls: list[ChatToolCall] = []
    reasoning: str = ""  # размышления модели (тумблер «служебные»)
    timestamp: datetime
    platform_message_id: str | None  # id TG-сообщения (у cron нет)
    finish_reason: str | None


class ChatSessionsOut(BaseModel):
    sessions: list[ChatSession]
    unavailable: bool = False  # файла нет / схема state.db уехала — фронт показывает заглушку


class ChatMessagesOut(BaseModel):
    messages: list[ChatMessage]
    has_more: bool = False  # есть более ранние → кнопка «Показать раньше» (before_id)
    unavailable: bool = False
