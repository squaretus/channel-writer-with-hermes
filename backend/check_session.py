"""Проверка бандл-сессии аккаунта: коннект (через прокси если включён) + read-only get_me.

Запуск: .venv/bin/python check_session.py  (конфиг берётся из .env / переменных окружения)
Прокси протух → USE_PROXY=false (коннект без прокси, риск принят). Включить: USE_PROXY=true.
"""
import asyncio

from telethon import TelegramClient

from app.config import settings
from app.telegram.bundle import load_bundle


async def main() -> None:
    b = load_bundle(settings.bundle_dir, settings.account_id, settings.proxy_type or None)
    proxy = b["proxy"] if settings.use_proxy else None
    print(f"proxy: {'on ' + str(proxy.get('proxy_type')) if proxy else 'off (без прокси)'}")
    client = TelegramClient(b["session"], b["api_id"], b["api_hash"], proxy=proxy)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            print("NOT AUTHORIZED — сессия мертва или прокси неверен")
            return
        me = await client.get_me()
        print(f"OK: id={me.id} @{me.username} {me.first_name or ''}")
        chans = [d async for d in client.iter_dialogs(limit=300) if d.is_channel]
        print(f"каналов в подписках: {len(chans)}")
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
