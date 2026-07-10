"""Админ-роутер: витрина MCP-тулов Hermes. Читает ЖИВОЙ реестр FastMCP (тот же объект, что поднимает
mcp-сервер) — список всегда ровно тот, что видит агент, без ручной синхронизации."""
from __future__ import annotations

import functools
import inspect
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.mcp.tools as _tools_pkg
from app.mcp import mcp

from ...database import get_session
from ...models.mcp_tool_usage import McpToolUsage
from ...schemas.mcp_tool import McpToolOut

router = APIRouter(prefix="/admin", tags=["mcp"])

# Порядок категорий на странице; неизвестные/без категории — в конец.
_CATEGORY_ORDER = ["Сбор/лента", "Публикация", "Черновики/одобрение", "Прочее"]

_TOOLS_DIR = Path(_tools_pkg.__path__[0])


@functools.lru_cache(maxsize=None)  # файлы тулов статичны в рамках процесса
def _tool_source(name: str) -> str:
    """Исходник тула для витрины: по конвенции имя тула == имя файла app/mcp/tools/<имя>.py.
    Файла нет (тул объявлен не по конвенции) → fallback inspect.getsource оригинальной функции
    (functools.wraps в registry.tool сохраняет __wrapped__) → ""."""
    try:
        return (_TOOLS_DIR / f"{name}.py").read_text(encoding="utf-8")
    except OSError:
        pass
    try:
        t = mcp._tool_manager.get_tool(name)
        return inspect.getsource(inspect.unwrap(t.fn))
    except Exception:  # noqa: BLE001 — витрина не должна падать из-за исходника
        return ""


@router.get("/mcp-tools", response_model=list[McpToolOut])
async def list_mcp_tools(session: AsyncSession = Depends(get_session)):
    """Список тулов из живого реестра FastMCP + last_used_at из таблицы учёта, отсортированный
    по категориям, затем по имени.

    Читаем синхронный ``mcp._tool_manager.list_tools()`` (у Tool: name/description/parameters/meta).
    Если внутренний ``_tool_manager`` сломается при обновлении пакета — перейти на
    ``await mcp.list_tools()`` и читать поле ``_meta`` вместо ``.meta``.
    """
    used = {u.name: u.last_used_at for u in (await session.execute(select(McpToolUsage))).scalars()}
    order = {c: i for i, c in enumerate(_CATEGORY_ORDER)}
    tools = [
        McpToolOut(
            name=t.name,
            category=(t.meta or {}).get("category", "Прочее"),
            # cleandoc — на СЕРВЕРЕ (снять общий отступ docstring): фронт рендерит как есть,
            # не воспроизводя питоновскую логику.
            description=inspect.cleandoc(t.description) if t.description else "",
            parameters=t.parameters or {},
            last_used_at=used.get(t.name),
            source=_tool_source(t.name),
        )
        for t in mcp._tool_manager.list_tools()
    ]
    tools.sort(key=lambda x: (order.get(x.category, len(order)), x.name))
    return tools
