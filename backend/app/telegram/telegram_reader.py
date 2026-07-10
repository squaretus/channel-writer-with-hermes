"""Telethon-обёртка для backfill/pull-чтения (граница системы, только чтение).

Основной сбор в платформе — event-driven через ``listener.py``. Этот модуль оставлен
для опционального backfill (догон окна) свежеподписанного канала.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from telethon import TelegramClient

from .normalize import build_item, is_within_window


class TelegramReader:
    def __init__(
        self,
        *,
        api_id: int,
        api_hash: str,
        session,  # StringSession | str (путь к файловой сессии без .session)
        proxy: dict | None = None,
        default_hours: float,
        max_per_channel: int,
        wait_time: float,
    ) -> None:
        self._client = TelegramClient(session, api_id, api_hash, proxy=proxy)
        self._default_hours = default_hours
        self._max_per_channel = max_per_channel
        self._wait_time = wait_time
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        await self._client.connect()

    async def stop(self) -> None:
        await self._client.disconnect()

    async def is_authorized(self) -> bool:
        return await self._client.is_user_authorized()

    async def _targets(self, channels: list[str] | None) -> list:
        if channels:
            return [await self._client.get_entity(c) for c in channels]
        targets = []
        async for dialog in self._client.iter_dialogs():
            if dialog.is_channel:
                targets.append(dialog.entity)
        return targets

    async def fetch(
        self,
        *,
        hours: float | None = None,
        channels: list[str] | None = None,
        max_per_channel: int | None = None,
    ) -> dict:
        hours = self._default_hours if hours is None else hours
        cap = self._max_per_channel if max_per_channel is None else max_per_channel
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        items: list[dict] = []

        async with self._lock:
            targets = await self._targets(channels)
            for entity in targets:
                title = (
                    getattr(entity, "title", None)
                    or getattr(entity, "username", None)
                    or str(getattr(entity, "id", "?"))
                )
                username = getattr(entity, "username", None)
                count = 0
                async for msg in self._client.iter_messages(entity, wait_time=self._wait_time):
                    if not is_within_window(msg.date, cutoff):
                        break
                    text = msg.message or ""
                    if not text:
                        continue
                    items.append(
                        build_item(
                            message_id=msg.id,
                            text=text,
                            channel_title=title,
                            username=username,
                            channel_id=entity.id,
                            published_at=msg.date.isoformat(),
                        )
                    )
                    count += 1
                    if count >= cap:
                        break

        return {"hours": hours, "channels": len(targets), "items": items}
