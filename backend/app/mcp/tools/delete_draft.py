from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _resolve_draft
from app.mcp.registry import tool
from app.services import posts as posts_svc


@tool(category="Черновики/одобрение")
async def delete_draft(draft_id: str | None = None) -> dict:
    """Сотри черновик из базы («выкинь/не сохраняй»); draft_id — какой (без него — последний).
    В отличие от reject_draft новости-источники остаются pending — тему можно взять снова."""
    async with SessionLocal() as session:
        draft, err = await _resolve_draft(session, draft_id)
        if draft is None:
            return {"ok": False, "error": err}
        draft_id = str(draft.id)
        await session.delete(draft)  # post_sources уйдут каскадом; статусы новостей не трогаем
        await session.commit()
    return {"ok": True, "draft_id": draft_id}
