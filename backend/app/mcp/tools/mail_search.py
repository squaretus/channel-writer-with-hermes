from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool
from app.mcp.mail_helpers import brief


@tool(category="Почта")
async def mail_search(query: str, limit: int = 10) -> dict:
    """Найди письма по смыслу и словам (ilike + семантика/RAG) → {ok, found, messages}. У каждого
    письма есть id для mail_read и thread_key для mail_thread. Пустой query → пусто."""
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "пустой запрос"}
    limit = max(1, min(int(limit), 30))
    async with SessionLocal() as session:
        from app.services.mail_search import search_mail_live

        rows = await search_mail_live(session, query=q, limit=limit)
    return {"ok": True, "found": len(rows), "messages": [brief(r) for r in rows]}
