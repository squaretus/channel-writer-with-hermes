from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _msg_dict
from app.mcp.registry import tool
from app.services import messages as messages_svc


@tool(category="Сбор/лента")
async def get_archive(limit: int = 8) -> list[dict]:
    """Верни СТАРЫЕ новости из архива для РЕТРО-постов (случайная выборка; age_days — возраст темы).
    Перед ретро-постом проверь через web_search, что с темой СЕЙЧАС; нет свежего развития —
    пропусти тему, старьё не постим."""
    async with SessionLocal() as session:
        rows = await messages_svc.list_archive_unused(session, limit=limit)
    return [_msg_dict(m) for m in rows]
