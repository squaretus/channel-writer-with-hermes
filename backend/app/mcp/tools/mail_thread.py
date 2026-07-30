from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool
from app.mcp.mail_helpers import brief


@tool(category="Почта")
async def mail_thread(thread_key: str) -> dict:
    """Вся переписка по цепочке (thread_key из mail_search/mail_read), от старых к свежим →
    {ok, count, messages}. Полезно перед выводом «кто кому что обещал»."""
    async with SessionLocal() as session:
        from app.services import mail_messages as svc

        rows = await svc.get_thread(session, thread_key)
    return {"ok": True, "count": len(rows), "messages": [brief(r) for r in rows]}
