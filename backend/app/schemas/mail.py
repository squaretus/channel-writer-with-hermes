"""Схемы экрана «Почта»."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class MailAccountOut(BaseModel):
    """Пароль наружу НЕ отдаётся ни в каком виде — только факт его наличия неявно (ящик существует)."""

    id: str
    label: str
    email: str
    enabled: bool
    last_sync_at: datetime | None = None
    last_error: str = ""
    total_messages: int = 0
    without_body: int = 0
    folders: int = 0
    imap_host: str = ""
    provider: str = "other"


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


class MailHygieneUpdate(BaseModel):
    enabled: bool
    reason: str = ""


class MailOverviewOut(BaseModel):
    hygiene_enabled: bool
    secret_key_ready: bool
    accounts: list[MailAccountOut]
    queued: int


class MailPresetOut(BaseModel):
    provider: str
    title: str
    imap_host: str
    imap_port: int
    hint: str


class MailAccountCreate(BaseModel):
    label: str = ""
    email: str
    password: str
    imap_host: str = ""
    imap_port: int = 993


class MailAccountUpdate(BaseModel):
    label: str | None = None
    password: str | None = None
    enabled: bool | None = None


class MailTestRequest(BaseModel):
    email: str
    password: str
    imap_host: str = ""
    imap_port: int = 993


class MailFolderOut(BaseModel):
    name: str
    role: str


class MailTestResult(BaseModel):
    ok: bool
    error: str = ""
    folders: list[MailFolderOut] = []
    warnings: list[str] = []


class MailActionResult(BaseModel):
    ok: bool
    error: str = ""
