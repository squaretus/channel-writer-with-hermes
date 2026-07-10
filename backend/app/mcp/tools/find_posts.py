from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _post_meta_dict
from app.mcp.registry import tool
from app.services import posts as posts_svc


@tool(category="Сбор/лента")
async def find_posts(query: str, limit: int = 10) -> list[dict]:
    """Найди свои ПРОШЛЫЕ посты по теме/сущности (поиск по саммари/тексту/тегам) — чтобы связать события
    в нарратив («помните, X сделал Y…»). Пустой query → пусто. Компактно, без полных текстов."""
    q = (query or "").strip()
    if not q:
        return []
    limit = max(1, min(int(limit), 30))
    async with SessionLocal() as session:
        rows = await posts_svc.find_posted(session, query=q, limit=limit)
    return [_post_meta_dict(p) for p in rows]
