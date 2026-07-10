from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _resolve_draft
from app.mcp.registry import tool
from app.services import messages as messages_svc
from app.services import posts as posts_svc


@tool(category="Черновики/одобрение")
async def reject_draft(draft_id: str | None = None) -> dict:
    """Отклони черновик (владелец отказал; `draft_id` — какой, не передан — последний).
    Помечает черновик и ВСЕ его новости-источники rejected."""
    async with SessionLocal() as session:
        draft, err = await _resolve_draft(session, draft_id)
        if draft is None:
            return {"ok": False, "error": err}
        draft.status = "rejected"
        for mid in await posts_svc.post_source_ids(session, draft.id):
            try:
                await messages_svc.set_message_status(session, mid, "rejected")
            except ValueError:
                pass
        await session.commit()
    return {"ok": True}
