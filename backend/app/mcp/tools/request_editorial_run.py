from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool
from app.schemas.editorial_supervisor import EditorialAgentRequestOut
from app.services.editorial_supervisor import EditorialDisabledError, submit_request


@tool(category="Управление редактором")
async def request_editorial_run(
    instruction: str, mode: str = "research", skill: str | None = None
) -> dict:
    """Поручи отдельному Hermes-редактору исследование или подготовку черновика.

    mode: research | draft | task. Все три режима физически не имеют инструментов публикации.
    skill — точное имя из list_editorial_capabilities.
    Запрос асинхронный: используй get_editorial_run для результата.
    Для точного поручения владельца на изменение используй доступный тебе guarded tool напрямую.
    Мост не раскрывает секреты редактора.
    """
    if len((instruction or "").strip()) < 3:
        return {"ok": False, "error": "instruction слишком короткая"}
    async with SessionLocal() as session:
        try:
            request = await submit_request(
                session, instruction=instruction, mode=mode, skill=skill
            )
        except (EditorialDisabledError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
    return {"ok": request.status != "failed", **EditorialAgentRequestOut.model_validate(request).model_dump(mode="json")}
