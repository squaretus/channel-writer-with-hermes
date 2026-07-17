from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool
from app.schemas.editorial_supervisor import EditorialControlOut
from app.services.editorial_control import set_enabled


@tool(category="Управление редактором")
async def set_editorial_enabled(enabled: bool, reason: str = "") -> dict:
    """Включи или останови редактора. При остановке новые задания и публикации блокируются сервером."""
    async with SessionLocal() as session:
        control = await set_enabled(session, enabled=enabled, reason=reason)
    return {"ok": True, **EditorialControlOut.model_validate(control).model_dump(mode="json")}

