from __future__ import annotations

from app.config import settings
from app.mcp.registry import tool
from app.services import soul as soul_svc


@tool(category="Персона")
async def read_soul() -> dict:
    """Прочитай свою персону (SOUL.md) — роль/правила/тон канала. Для самоосознания и ПЕРЕД edit_soul.
    Возвращает content + char_count + cap (лимит символов)."""
    return await soul_svc.read_soul(settings.hermes_soul_path)
