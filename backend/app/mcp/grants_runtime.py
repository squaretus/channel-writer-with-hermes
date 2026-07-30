"""Рантайм грантов внутри MCP-процесса: кэш выключенных тулов + фильтр ``tools/list``.

Кэш на 10 секунд — компромисс: SELECT на каждый вызов тула не нужен, а владелец не должен ждать
эффекта дольше, чем успевает переключить вкладку.

Настоящая граница — проверка на ВЫЗОВЕ (``registry.tool``). Фильтр списка существует лишь чтобы
агент не видел лишнего в следующей сессии: Hermes всё равно кэширует ``tools/list``, так что
мгновенности здесь не бывает по определению.
"""
from __future__ import annotations

import time

from app.services.tool_grants import disabled_tools

_TTL_SECONDS = 10.0
_cache: dict[str, str] = {}
_loaded_at = 0.0


def invalidate() -> None:
    """Сбросить TTL, чтобы следующий вызов перечитал гранты из БД."""
    global _loaded_at
    _loaded_at = 0.0


async def _refresh(profile: str) -> dict[str, str]:
    global _cache, _loaded_at
    now = time.monotonic()
    if _loaded_at and (now - _loaded_at) < _TTL_SECONDS:
        return _cache

    from app.database import SessionLocal

    try:
        async with SessionLocal() as session:
            _cache = await disabled_tools(session, profile)
        _loaded_at = now
    except Exception:  # noqa: BLE001
        # БД недоступна: не роняем тул и не открываем доступ шире — держим прошлый снимок.
        pass
    return _cache


async def is_disabled(profile: str, tool: str) -> str | None:
    """Причина, если тул выключен владельцем, иначе None."""
    return (await _refresh(profile)).get(tool)


def install_list_filter() -> None:
    """Скрыть выключенные тулы из ``tools/list``.

    Трогаем приватный ``mcp._tool_manager`` — тем же способом, что уже делает
    ``api/v1/admin_mcp.py``; при апгрейде пакета проверять оба места.

    ``list_tools`` синхронный и вызывается изнутри работающего event loop, поэтому ходить отсюда в
    БД нельзя: читаем только снимок кэша, который наполняет асинхронный ``is_disabled``. Следствие
    приемлемое — сразу после старта процесса, до первого вызова любого тула, список ещё
    неотфильтрован."""
    from app.mcp.registry import mcp

    manager = mcp._tool_manager
    original = manager.list_tools

    def filtered():
        return [t for t in original() if t.name not in _cache]

    manager.list_tools = filtered  # type: ignore[method-assign]
