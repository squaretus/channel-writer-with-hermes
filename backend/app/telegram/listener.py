"""Персистентный event-listener одного аккаунта (граница системы — Telethon).

Только чтение: держит коннект, на ``NewMessage`` из канала зовёт ``on_message``.
Никаких отправок/записи через юзер-аккаунт.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from telethon import TelegramClient, events

from ..services.ingestion import should_ingest
from .bundle import load_bundle

OnMessage = Callable[[object, object, object], Awaitable[None]]


class AccountListener:
    def __init__(
        self,
        *,
        account,
        on_message: OnMessage,
        on_album: OnMessage | None = None,
        wait_time: float = 1.0,
    ) -> None:
        bundle = load_bundle(account.bundle_dir, account.account_ref, account.proxy_type or None)
        # Прокси — только если аккаунт помечен use_proxy (пользователь выбрал без прокси).
        proxy = bundle["proxy"] if account.use_proxy else None
        self._client = TelegramClient(bundle["session"], bundle["api_id"], bundle["api_hash"], proxy=proxy)
        self._account = account
        self._on_message = on_message
        self._on_album = on_album
        self._wait_time = wait_time

    async def start(self):
        """Коннект + регистрация хендлеров. Возвращает `me` (для статуса аккаунта)."""
        await self._client.connect()
        if not await self._client.is_user_authorized():
            raise RuntimeError("session not authorized")
        me = await self._client.get_me()
        # html parse-mode → message.text отдаёт форматированный HTML (сохраняем разметку).
        self._client.parse_mode = "html"
        self._client.add_event_handler(self._handle, events.NewMessage())
        if self._on_album is not None:
            self._client.add_event_handler(self._handle_album, events.Album())
        return me

    async def _handle(self, event) -> None:
        msg = event.message
        # Часть альбома (медиа-группы) — обрабатывает Album-хендлер как одну запись.
        if getattr(msg, "grouped_id", None):
            return
        text = msg.message or ""
        has_media = bool(getattr(msg, "media", None))
        if not should_ingest(getattr(event, "is_channel", False), text, has_media):
            return
        chat = event.chat or await event.get_chat()
        await self._on_message(self._account, event, chat)

    async def _handle_album(self, event) -> None:
        if not getattr(event, "is_channel", False):
            return
        chat = event.chat or await event.get_chat()
        await self._on_album(self._account, event, chat)

    async def run_until_disconnected(self) -> None:
        await self._client.run_until_disconnected()

    async def is_healthy(self) -> bool:
        """Жив ли коннект: подключён И сессия ещё авторизована. Любая ошибка → нездоров."""
        try:
            if not self._client.is_connected():
                return False
            return await self._client.is_user_authorized()
        except Exception:  # noqa: BLE001
            return False

    async def stop(self) -> None:
        await self._client.disconnect()
