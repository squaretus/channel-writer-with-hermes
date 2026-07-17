from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool
from app.schemas.editorial_supervisor import EditorialAgentRequestOut
from app.services.editorial_supervisor import get_request, refresh_request


@tool(category="Управление редактором")
async def get_editorial_run(request_id: str) -> dict:
    """Получи состояние и результат ранее порученной редактору задачи."""
    async with SessionLocal() as session:
        request = await get_request(session, request_id)
        if request is None:
            return {"ok": False, "error": "editorial request не найден"}
        request = await refresh_request(session, request)
    return {"ok": request.status != "failed", **EditorialAgentRequestOut.model_validate(request).model_dump(mode="json")}

