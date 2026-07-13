from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _draft_dict
from app.mcp.registry import tool
from app.services import posts as posts_svc


@tool(category="Черновики/одобрение")
async def get_latest_draft() -> dict:
    """Верни последний черновик на одобрении: draft_id, text, media_path, sources
    (message_id + url). Нет черновика → ok=false."""
    async with SessionLocal() as session:
        draft = await posts_svc.latest_draft(session)
        if draft is None:
            return {"ok": False, "error": "нет черновика на одобрении"}
        return await _draft_dict(session, draft)
