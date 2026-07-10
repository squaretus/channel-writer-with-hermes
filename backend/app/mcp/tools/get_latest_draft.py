from __future__ import annotations

from app.database import SessionLocal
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
        mids = await posts_svc.post_source_ids(session, draft.id)
        sources: list[dict] = []
        if mids:
            from sqlalchemy import select

            from app.models.message import Message

            rows = (await session.execute(select(Message).where(Message.id.in_(mids)))).scalars()
            by_id = {m.id: m for m in rows}
            sources = [
                {"message_id": str(mid), "url": by_id[mid].url if mid in by_id else None}
                for mid in mids
            ]
        return {
            "ok": True,
            "draft_id": str(draft.id),
            "text": draft.text,
            "media_path": posts_svc.draft_media_path(draft),
            "source_message_id": sources[0]["message_id"] if sources else None,
            "source_url": sources[0]["url"] if sources else None,
            "source_message_ids": [s["message_id"] for s in sources],
            "sources": sources,
        }
