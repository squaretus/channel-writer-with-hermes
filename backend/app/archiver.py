"""Архиватор: фоновый цикл, который уводит устаревшие свежие новости (pending) в архив (archived).

Старьё уходит из свежей ленты (`get_pending` перестаёт его отдавать → основной агент постит только свежее),
но сохраняется для ретро-постов (`get_archive` → ретро-пайплайн). Стартует в lifespan backend рядом с RSS-поллером."""
from __future__ import annotations

import asyncio

from .config import settings
from .database import SessionLocal
from .services import messages as messages_svc

# Как часто крутить архивацию (раз в час достаточно — порог измеряется днями).
_ARCHIVE_INTERVAL = 3600.0


async def run_archiver() -> None:
    """Бесконечный цикл архивации pending → archived старше settings.pending_max_age_days."""
    while True:
        try:
            async with SessionLocal() as session:
                n = await messages_svc.archive_stale(session, settings.pending_max_age_days)
            if n:
                print(f"[archiver] в архив ушло {n} новостей (старше {settings.pending_max_age_days} дн)")
        except Exception as e:  # noqa: BLE001
            print(f"[archiver] цикл: ошибка {e}")
        await asyncio.sleep(_ARCHIVE_INTERVAL)
