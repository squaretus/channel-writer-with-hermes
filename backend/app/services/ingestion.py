"""Pure-логика приёма события Telegram → поля строки messages. Без I/O и Telethon."""
from __future__ import annotations

from datetime import datetime

from ..telegram.normalize import build_item


def should_ingest(is_channel: bool, text: str | None, has_media: bool = False) -> bool:
    """Берём каналы с текстом ИЛИ с медиа (даже без подписи)."""
    return bool(is_channel and ((text or "").strip() or has_media))


def ingest_fields(
    *,
    message_id: int,
    text: str | None,
    channel_title: str,
    username: str | None,
    channel_id: int | str,
    received_at: datetime,
    html: str = "",
    media: list | None = None,
) -> dict:
    """Событие → dict полей для INSERT в messages (общая схема + hash дедупа)."""
    item = build_item(
        message_id=message_id,
        text=text,
        channel_title=channel_title,
        username=username,
        channel_id=channel_id,
        published_at=received_at.isoformat(),
    )
    return {
        "channel_key": item["source"],
        "channel_title": channel_title,
        "title": item["title"],
        "text": item["text"],
        "html": html or "",
        "url": item["url"],
        "hash": item["hash"],
        "media": media or [],
        "received_at": received_at,
    }
