from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.mcp.registry import tool


@tool(category="Почта")
async def mail_queue_add(stream_id: str, rationale: str) -> dict:
    """Положи поток в очередь на отписку — владелец решит сам. Отписаться ты не можешь и тула для
    этого нет. rationale — коротко, почему поток лишний (сколько писем, за какой срок, сколько
    непрочитано). Поток с окончательным решением владельца вернёт ошибку."""
    if not (rationale or "").strip():
        return {"ok": False, "error": "нужно обоснование"}
    try:
        sid = uuid.UUID(str(stream_id))
    except (ValueError, AttributeError):
        return {"ok": False, "error": "некорректный stream_id"}

    async with SessionLocal() as session:
        from app.services.mail_streams import DecisionError, get_stream, queue_stream

        if await get_stream(session, sid) is None:
            return {"ok": False, "error": "поток не найден"}
        try:
            await queue_stream(session, sid, reason=rationale.strip(), by="agent")
        except DecisionError as e:
            return {"ok": False, "error": str(e)}
    return {"ok": True, "queued": str(sid)}
