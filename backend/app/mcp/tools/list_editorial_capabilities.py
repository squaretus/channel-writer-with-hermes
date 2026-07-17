from __future__ import annotations

from app.mcp.registry import tool
from app.services.editorial_capabilities import editorial_capability_catalog


@tool(category="Управление редактором")
async def list_editorial_capabilities() -> dict:
    """Покажи доступные режимы и общий repo-managed каталог skills редактора.

    У каждого skill есть delegation_modes; пустой список означает direct/cron-only workflow.
    Каталог не раскрывает токены и внутренние endpoint-ы. Для запуска используй
    request_editorial_run, передав совместимый mode и точное имя skill.
    """
    return {"ok": True, **editorial_capability_catalog()}
