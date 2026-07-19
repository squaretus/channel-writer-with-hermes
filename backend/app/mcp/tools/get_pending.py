from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _msg_dict
from app.mcp.registry import MCP_PROFILE, tool
from app.services.agents import agent_for_mcp_profile
from app.services import messages as messages_svc


@tool(category="Сбор/лента")
async def get_pending(limit: int = 5, offset: int = 0, query: str | None = None) -> dict:
    """Верни неразобранные новости ленты источников (status=pending), свежие первыми.
    query задан → поиск по ленте (ilike + семантика/RAG), лучшие первыми (offset игнорируется).
    ВАЖНО: смотри total_pending — это ВСЯ лента; без query показано окно limit/offset. Нужно больше —
    передай limit (1..30) и листай offset, не решай «новостей нет» по одному дефолтному вызову.
    text — превью 300 символов (text_truncated=true → полный текст через read_message(id)).
    id новости → source_message_ids, media_path → media_path в publish_researched_post.
    Возвращает {news: [...], showing, total_pending, has_more}."""
    from app.services import news_search
    from app.telegram.normalize import is_ad

    limit = max(1, min(int(limit), 30))
    offset = max(0, min(int(offset), 300))
    q = (query or "").strip()
    if q:
        async with SessionLocal() as session:
            rows = await news_search.search_messages_live(
                session,
                query=q,
                statuses=["pending"],
                agent_key=agent_for_mcp_profile(MCP_PROFILE),
                limit=limit,
            )
            total = await messages_svc.count_pending(session)
        news = [m for m in rows if not is_ad(m.title, m.text)]
        return {"news": [_msg_dict(m) for m in news], "showing": len(news),
                "total_pending": total, "has_more": False}
    async with SessionLocal() as session:
        rows = await messages_svc.list_pending(session, limit=(offset + limit) * 6)
        total = await messages_svc.count_pending(session)
    news = [m for m in rows if not is_ad(m.title, m.text)][offset:offset + limit]
    return {
        "news": [_msg_dict(m) for m in news],
        "showing": len(news),
        "total_pending": total,
        "has_more": offset + len(news) < total,
    }
