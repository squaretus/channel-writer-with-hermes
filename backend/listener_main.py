"""Долгоживущий процесс сбора: поднимает listener'ы по аккаунтам из БД,
пишет входящие сообщения в Postgres (status=pending). Отдельный systemd-юнит.

Запуск: poetry run python listener_main.py
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal, engine
from app.services import accounts as accounts_svc
from app.services import messages as messages_svc
from app.services.ingestion import ingest_fields
from app.services.reconcile import (
    plan_reconcile,
    retry_cooldown_cycles,
    select_reconnect_requests,
    tick_failed,
)
from app.telegram.listener import AccountListener

_LISTENER_LOCK_KEY = 20260702


async def _acquire_singleton_lock():
    """Держим отдельный коннект с pg_advisory_lock на всё время жизни процесса."""
    conn = await engine.connect()
    got = (await conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _LISTENER_LOCK_KEY})).scalar()
    if not got:
        await conn.close()
        return None
    return conn


async def _download_media(client, chat_id: int, msg) -> list:
    """Фото — целиком; видео / картинки-документы — превью-thumbnail. По одному msg (в т.ч. альбома)."""
    if not getattr(msg, "media", None):
        return []
    d = Path(settings.media_dir) / f"{chat_id}_{msg.id}"

    def ref(kind: str, path: str | None = None) -> dict:
        r: dict = {"type": kind}
        if path:
            r["src"] = f"/api/v1/media/{d.name}/{Path(path).name}"
        return r

    try:
        if getattr(msg, "photo", None):
            d.mkdir(parents=True, exist_ok=True)
            p = await client.download_media(msg, file=str(d / "0.jpg"))
            return [ref("photo", p)] if p else []
        if getattr(msg, "video", None) or getattr(msg, "video_note", None):
            d.mkdir(parents=True, exist_ok=True)
            t = await client.download_media(msg, file=str(d / "thumb.jpg"), thumb=-1)
            return [ref("video", t)]
        if getattr(msg, "document", None):
            mime = getattr(msg.document, "mime_type", "") or ""
            d.mkdir(parents=True, exist_ok=True)
            if mime.startswith("image/"):
                p = await client.download_media(msg, file=str(d / "0"))
                return [ref("photo", p)] if p else []
            t = await client.download_media(msg, file=str(d / "thumb.jpg"), thumb=-1)
            return [ref("file", t)] if t else []
    except Exception as e:  # noqa: BLE001
        print(f"[media] {chat_id}_{msg.id} download failed: {e}")
    return []


def _chat_meta(chat) -> tuple[str | None, str]:
    username = getattr(chat, "username", None)
    title = getattr(chat, "title", None) or username or str(getattr(chat, "id", "?"))
    return username, title


async def _save(account, *, msg, title, username, chat_id, html, media) -> object:
    fields = ingest_fields(
        message_id=msg.id,
        text=msg.message,
        channel_title=title,
        username=username,
        channel_id=chat_id,
        received_at=msg.date,
        html=html,
        media=media,
    )
    async with SessionLocal() as session:
        return await messages_svc.save_message(session, account.id, fields)


async def _on_message(account, event, chat) -> None:
    username, title = _chat_meta(chat)
    media = await _download_media(event.client, chat.id, event.message)
    new_id = await _save(
        account, msg=event.message, title=title, username=username,
        chat_id=chat.id, html=event.message.text or "", media=media,
    )
    if new_id:
        print(f"[msg] {title}: {(event.message.message or '')[:50]}")


async def _on_album(account, event, chat) -> None:
    """Альбом (медиа-группа) → одна запись: подпись + все фото/превью."""
    msgs = [m for m in event.messages if m is not None]
    if not msgs:
        return
    username, title = _chat_meta(chat)
    cap = next((m for m in msgs if (m.message or "").strip()), msgs[0])
    media: list = []
    for m in msgs:
        media += await _download_media(event.client, chat.id, m)
    new_id = await _save(
        account, msg=cap, title=title, username=username,
        chat_id=chat.id, html=cap.text or "", media=media,
    )
    if new_id:
        print(f"[album] {title}: {(cap.message or '')[:50]} (+{len(media)} media)")


async def _start_one(acc) -> AccountListener | None:
    """Поднимает listener одного аккаунта, обновляет его статус. None — если не удалось.

    Конструктор AccountListener открывает файл сессии (может кинуть на битом бандле),
    поэтому создание клиента — тоже под try: плохой аккаунт не должен ронять весь пул.
    """
    try:
        listener = AccountListener(
            account=acc, on_message=_on_message, on_album=_on_album,
            wait_time=settings.listener_wait_time,
        )
        me = await listener.start()
    except Exception as e:  # noqa: BLE001
        async with SessionLocal() as session:
            await accounts_svc.set_status(session, acc.id, "error", last_error=str(e))
        print(f"[listener] error: {acc.label}: {e}")
        return None
    async with SessionLocal() as session:
        await accounts_svc.set_status(
            session, acc.id, "online", last_error=None,
            tg_user_id=str(me.id), tg_username=getattr(me, "username", None),
        )
    print(f"[listener] online: {acc.label} @{getattr(me, 'username', None)} id={me.id}")
    return listener


_DB_BACKOFF = [1, 2, 5, 10, 30]


async def _load_accounts_resilient(state: dict):
    """Прочитать аккаунты, переживая временную потерю БД (backoff 1,2,5,10,30с). Ошибку логируем
    ОДИН раз на изменение состояния; None → пропустить цикл, НЕ трогая живые listener'ы (Telethon-
    клиенты не уничтожаем из-за единичного DB-сбоя)."""
    for delay in [0, *_DB_BACKOFF]:
        if delay:
            await asyncio.sleep(delay)
        try:
            async with SessionLocal() as session:
                accs = await accounts_svc.list_accounts(session)
            if state.get("db_down"):
                print("[listener] БД снова доступна")
                state["db_down"] = False
            return accs
        except Exception as e:  # noqa: BLE001
            if not state.get("db_down"):
                print(f"[listener] БД недоступна — listener'ы сохраняю, ретрай с backoff: {e}")
                state["db_down"] = True
    return None


async def main() -> None:
    lock_conn = await _acquire_singleton_lock()
    if lock_conn is None:
        print("[listener] другой listener уже держит advisory-lock — выхожу")
        return

    async with SessionLocal() as session:
        await accounts_svc.get_or_seed_default(
            session,
            label=settings.account_label,
            bundle_dir=settings.bundle_dir,
            account_ref=settings.account_id,
            use_proxy=settings.use_proxy,
            proxy_type=settings.proxy_type,
        )

    active: dict = {}
    failed: dict = {}
    db_state: dict = {}
    cooldown = retry_cooldown_cycles(settings.reconnect_retry_interval, settings.reconcile_interval)
    print(
        f"[listener] reconcile-цикл каждые {settings.reconcile_interval}s, "
        f"ретрай упавших раз в {settings.reconnect_retry_interval:.0f}s"
    )
    while True:
        tick_failed(failed)

        accounts = await _load_accounts_resilient(db_state)
        if accounts is None:
            await asyncio.sleep(settings.reconcile_interval)
            continue
        by_id = {a.id: a for a in accounts}

        # Ручной форс из админки: сбрасываем cooldown, снимаем живой listener и гасим флаг —
        # plan_reconcile увидит аккаунт в to_add и _start_one переподнимет его в этом же цикле.
        for acc_id in select_reconnect_requests(accounts):
            failed.pop(acc_id, None)
            listener = active.pop(acc_id, None)
            if listener is not None:
                try:
                    await listener.stop()
                except Exception as e:  # noqa: BLE001
                    print(f"[listener] stop forced {acc_id}: {e}")
            async with SessionLocal() as session:
                await accounts_svc.clear_reconnect_request(session, acc_id)
            print(f"[listener] форс переподключения: {acc_id}")

        for acc_id, listener in list(active.items()):
            if acc_id not in by_id:
                continue
            if not await listener.is_healthy():
                try:
                    await listener.stop()
                except Exception as e:  # noqa: BLE001
                    print(f"[listener] stop unhealthy {acc_id}: {e}")
                active.pop(acc_id, None)
                async with SessionLocal() as session:
                    await accounts_svc.set_status(session, acc_id, "error", last_error="listener disconnected")
                attempts = failed.get(acc_id, {}).get("attempts", 0) + 1
                failed[acc_id] = {"attempts": attempts, "cooldown": cooldown}
                print(f"[listener] нездоров, снят (ретрай через {settings.reconnect_retry_interval:.0f}s): {acc_id}")

        to_add, to_remove = plan_reconcile(active.keys() | failed.keys(), by_id.keys())

        for acc_id in to_remove:
            failed.pop(acc_id, None)
            listener = active.pop(acc_id, None)
            if listener is not None:
                try:
                    await listener.stop()
                except Exception as e:  # noqa: BLE001
                    print(f"[listener] stop {acc_id}: {e}")
                print(f"[listener] снят: {acc_id}")

        for acc_id in to_add:
            listener = await _start_one(by_id[acc_id])
            if listener is not None:
                active[acc_id] = listener
                failed.pop(acc_id, None)
            else:
                attempts = failed.get(acc_id, {}).get("attempts", 0) + 1
                failed[acc_id] = {"attempts": attempts, "cooldown": cooldown}

        # Heartbeat активных listener'ов — API отличает живую сессию от залипшего reconnecting.
        try:
            async with SessionLocal() as session:
                await accounts_svc.touch_listener_heartbeat(session, list(active.keys()))
        except Exception:  # noqa: BLE001 — heartbeat вторичен, не рушим цикл
            pass

        await asyncio.sleep(settings.reconcile_interval)


if __name__ == "__main__":
    asyncio.run(main())
