from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _post_meta_dict
from app.mcp.registry import MCP_PROFILE, tool
from app.services.agents import agent_for_mcp_profile
from app.services import news_search


@tool(category="Сбор/лента")
async def find_posts(query: str, limit: int = 10, include_drafts: bool = True) -> list[dict]:
    """Найди свои ПРОШЛЫЕ посты И черновики по теме (ilike + семантика/RAG по заголовкам) — ПРОВЕРЬ
    ПЕРЕД черновиком, не предлагал ли уже такой материал (дедуп), и связывай события в нарратив.
    include_drafts=false → только опубликованные. Пустой query → пусто. Компактно, без полных текстов."""
    q = (query or "").strip()
    if not q:
        return []
    limit = max(1, min(int(limit), 30))
    statuses = ["draft", "posted"] if include_drafts else ["posted"]
    async with SessionLocal() as session:
        rows = await news_search.search_posts_live(
            session,
            query=q,
            statuses=statuses,
            agent_key=agent_for_mcp_profile(MCP_PROFILE),
            limit=limit,
        )
    return [_post_meta_dict(p) for p in rows]
