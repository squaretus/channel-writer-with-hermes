"""Схемы экрана «Почта»."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class MailAccountOut(BaseModel):
    id: str
    label: str
    email: str
    enabled: bool
    last_sync_at: datetime | None = None
    last_error: str = ""
    total_messages: int = 0
    without_body: int = 0
    folders: int = 0


class MailStreamOut(BaseModel):
    id: str
    stream_key: str
    display_name: str
    kind: str
    msg_count: int
    unread_count: int
    spam_count: int
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    unsubscribe_url: str | None = None
    unsubscribe_mailto: str | None = None
    one_click: bool = False
    decision: str | None = None
    can_one_click: bool = False
    blocked_reason: str = ""
    rationale: str = ""


class MailOverviewOut(BaseModel):
    sync_enabled: bool
    accounts: list[MailAccountOut]
    queued: int


class MailActionResult(BaseModel):
    ok: bool
    error: str = ""
