"""Схемы «Чатов с агентами»: сессии Hermes (TG-диалог + cron-прогоны) и сообщения-баблы.
Источник — SQLite state.db Hermes (services/hermes_chat), не наша БД."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ChatSession(BaseModel):
    id: str
    source: str
    user_id: str | None
    chat_id: str | None
    chat_type: str | None
    display_name: str | None
    title: str | None
    model: str | None
    started_at: datetime
    ended_at: datetime | None
    message_count: int


class ChatToolCall(BaseModel):
    name: str
    arguments: str


class ChatMessage(BaseModel):
    id: int
    role: str
    content: str
    tool_name: str | None
    tool_calls: list[ChatToolCall] = []
    reasoning: str = ""
    timestamp: datetime
    platform_message_id: str | None
    finish_reason: str | None


class ChatSessionsOut(BaseModel):
    sessions: list[ChatSession]
    unavailable: bool = False


class ChatMessagesOut(BaseModel):
    messages: list[ChatMessage]
    has_more: bool = False
    unavailable: bool = False
