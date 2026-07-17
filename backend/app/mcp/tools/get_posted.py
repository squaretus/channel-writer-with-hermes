from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _channel_post_url, _msg_dict
from app.mcp.registry import MCP_PROFILE, tool
from app.services.agents import agent_for_mcp_profile
from app.services import messages as messages_svc
from app.services import posts as posts_svc


@tool(category="Сбор/лента")
async def get_posted(limit: int = 10, query: str | None = None) -> list[dict]:
    """Верни новости, уже использованные в публикациях (status=posted), свежие первыми.
    query задан → поиск по опубликованным (ilike + семантика/RAG), лучшие первыми.
    Плюс post_id, post_url (ссылка на НАШ пост) и summary/topics поста — проверить, не постили ли тему,
    и найти пост для edit_post/delete_post. Для быстрой проверки дублей за день удобнее recent_posts."""
    from app.services import news_search

    q = (query or "").strip()
    async with SessionLocal() as session:
        if q:
            rows = await news_search.search_messages_live(
                session,
                query=q,
                statuses=["posted"],
                agent_key=agent_for_mcp_profile(MCP_PROFILE),
                limit=limit,
            )
        else:
            rows = await messages_svc.list_posted(session, limit=limit)
        pmap = await posts_svc.posts_by_message_ids(session, [m.id for m in rows])
    out: list[dict] = []
    for m in rows:
        d = _msg_dict(m)
        p = pmap.get(m.id)
        d["post_id"] = str(p.id) if p else None
        d["post_url"] = _channel_post_url(p.target, p.external_id) if p and p.external_id else None
        d["summary"] = (p.summary or "") if p else ""
        d["topics"] = list(p.topics or []) if p else []
        out.append(d)
    return out
