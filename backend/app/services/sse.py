"""SSE-стрим сообщений (по паттерну blik): опрос БД на новые строки + кадры.

Генератор развязан от БД через инъекции (`fetch_since`/`serialize`/`is_disconnected`/`sleep`)
— тестируется без сети и без реального Postgres.
"""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any


def format_frame(event: str | None, data: str) -> str:
    """SSE-кадр. event=None → комментарий/heartbeat ``: <data>``."""
    if event is None:
        return f": {data}\n\n"
    return f"event: {event}\ndata: {data}\n\n"


def sse_headers() -> dict[str, str]:
    """Заголовки SSE-ответа. КРИТИЧНО ``no-transform``: без него компрессор перед бэкендом
    (Next.js `compress:true` в проде, nginx gzip) сжимает поток event-stream и БУФЕРИЗУЕТ его —
    браузер не получает ни одного кадра, лайв-лента «висит». ``no-transform`` запрещает такое сжатие;
    ``X-Accel-Buffering: no`` дополнительно отключает буферизацию в nginx."""
    return {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}


async def message_event_stream(
    *,
    is_disconnected: Callable[[], Awaitable[bool]],
    fetch_since: Callable[[Any], Awaitable[list]],
    serialize: Callable[[Any], dict],
    initial_cursor: Any,
    interval: float,
    max_seconds: float,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> AsyncIterator[str]:
    cursor = initial_cursor
    yield format_frame(None, "connected")
    elapsed = 0.0
    while elapsed < max_seconds:
        if await is_disconnected():
            break
        rows = await fetch_since(cursor)
        if rows:
            for row in rows:
                cursor = row.id
                yield format_frame("message", json.dumps(serialize(row), default=str, ensure_ascii=False))
        else:
            yield format_frame(None, "keepalive")
        await sleep(interval)
        elapsed += interval
