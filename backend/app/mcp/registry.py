"""Единый реестр MCP-тулов (FastMCP). И сервер (`mcp_main.py`), и админ-API витрины тулов
(`api/v1/admin_mcp.py`) импортируют ЭТОТ же объект — источник правды один, страница не может
разойтись с тем, что реально видит Hermes.

Тулы регистрируются нашим декоратором ``@tool`` (обёртка над ``mcp.tool``): он проставляет категорию
и на КАЖДЫЙ вызов пишет ``last_used_at`` (для витрины «актуальность тула»). ``functools.wraps`` сохраняет
имя/сигнатуру/docstring → схема тула для Hermes не меняется."""
from __future__ import annotations

import functools
from typing import Any, Callable

from mcp.server.fastmcp import FastMCP

mcp = FastMCP(
    "tgchan",
    host="0.0.0.0",
    port=9000,
    stateless_http=True,
    json_response=True,
)

TOOL_CATEGORIES: dict[str, str] = {}


async def _record_usage(name: str) -> None:
    """Отметить факт вызова тула (last_used_at=now, upsert по имени). Ошибки записи ГЛУШИМ —
    учёт использования не должен ронять сам тул."""
    try:
        from datetime import datetime, timezone

        from sqlalchemy.dialects.postgresql import insert

        from app.database import SessionLocal
        from app.models.mcp_tool_usage import McpToolUsage

        now = datetime.now(timezone.utc)
        stmt = (
            insert(McpToolUsage)
            .values(name=name, last_used_at=now)
            .on_conflict_do_update(index_elements=["name"], set_={"last_used_at": now})
        )
        async with SessionLocal() as session:
            await session.execute(stmt)
            await session.commit()
    except Exception:  # noqa: BLE001
        pass


def tool(*, category: str, **kwargs: Any) -> Callable:
    """Зарегистрировать MCP-тул с категорией и учётом использования. Применять вместо ``@mcp.tool``.

    Категорию храним в собственном реестре ``TOOL_CATEGORIES`` (её читает витрина
    ``api/v1/admin_mcp.py``), а НЕ через ``meta`` FastMCP — тот параметр нестабилен между
    версиями пакета (в mcp 1.12.4 ``FastMCP.tool()`` его не принимает)."""

    def deco(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kw: Any):
            await _record_usage(fn.__name__)
            return await fn(*args, **kw)

        TOOL_CATEGORIES[fn.__name__] = category
        return mcp.tool(**kwargs)(wrapper)

    return deco
