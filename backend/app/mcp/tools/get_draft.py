from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _draft_dict, _resolve_draft
from app.mcp.registry import tool


@tool(category="Черновики/одобрение")
async def get_draft(draft_id: str) -> dict:
    """Верни черновик по draft_id (форма как у get_latest_draft: text, media_path,
    sources). Неверный/чужой/не-черновик id → ok=false. Последний — get_latest_draft."""
    async with SessionLocal() as session:
        draft, error = await _resolve_draft(session, draft_id)
        if error:
            return {"ok": False, "error": error}
        return await _draft_dict(session, draft)
