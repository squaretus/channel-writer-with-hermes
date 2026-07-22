from __future__ import annotations

from app.mcp.registry import tool
from app.services.editorial_capabilities import editorial_capability_catalog


@tool(category="Управление редактором")
async def list_editorial_capabilities() -> dict:
    """Покажи общий repo-managed каталог skills редактора.

    Каталог не раскрывает токены и внутренние endpoint-ы: это витрина того, чем редактор
    располагает, а не способ запустить его.
    """
    return {"ok": True, **editorial_capability_catalog()}
