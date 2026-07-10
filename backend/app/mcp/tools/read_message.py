from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.mcp.helpers import _msg_dict
from app.mcp.registry import tool


@tool(category="Сбор/лента")
async def read_message(message_id: str) -> dict:
    """Верни ПОЛНЫЙ текст новости ленты по её id (в списках text обрезан до 300 символов).
    Прочитай новость целиком ПЕРЕД написанием поста. t.me-ссылку read_url не откроет —
    полный текст TG-новости только здесь."""
    from app.models.message import Message

    try:
        mid = uuid.UUID(message_id)
    except ValueError:
        return {"ok": False, "error": f"неверный message_id: {message_id}"}
    async with SessionLocal() as session:
        m = await session.get(Message, mid)
    if m is None:
        return {"ok": False, "error": "новость не найдена"}
    d = _msg_dict(m)
    d["text"] = m.text or ""
    d["text_truncated"] = False
    return {"ok": True, **d}
