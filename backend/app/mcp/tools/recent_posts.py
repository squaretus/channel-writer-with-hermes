from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _post_meta_dict
from app.mcp.registry import tool
from app.services import posts as posts_svc


@tool(category="Сбор/лента")
async def recent_posts(hours: int = 24, limit: int = 20) -> list[dict]:
    """Что ты УЖЕ ПОСТИЛ за последние `hours` часов — компактно (саммари + теги + ссылка), без полных
    текстов. Вызови ПЕРЕД черновиком: не бери тему, уже покрытую сегодня."""
    hours = max(1, min(int(hours), 168))
    limit = max(1, min(int(limit), 50))
    async with SessionLocal() as session:
        rows = await posts_svc.recent_posted(session, hours=hours, limit=limit)
    return [_post_meta_dict(p) for p in rows]
