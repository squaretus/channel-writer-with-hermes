from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _notify_owner_draft, _resolve_draft, _source_urls
from app.mcp.registry import tool
from app.services import posts as posts_svc


@tool(category="Черновики/одобрение")
async def edit_draft(text: str, draft_id: str | None = None) -> dict:
    """Замени текст черновика ТОЛЬКО после явной просьбы владельца о правке в пользовательском
    сообщении: text — новый текст целиком, draft_id — какой (без него — последний).
    Никогда не вызывай edit_draft для самостоятельной полировки сразу после save_draft: успешный
    save_draft завершает тот автономный проход. Владелец получит обновлённый черновик автоматически;
    не перепечатывай пост в ответе."""
    from app.telegram.normalize import strip_for_channel

    text = strip_for_channel(text)
    async with SessionLocal() as session:
        draft, err = await _resolve_draft(session, draft_id)
        if draft is None:
            return {"ok": False, "error": err}
        draft.text = text
        await session.commit()
        mids = await posts_svc.post_source_ids(session, draft.id)
        urls = await _source_urls(session, mids)
        has_media = bool(posts_svc.draft_media_path(draft))
        did = draft.id
        summary = draft.summary or ""
    owner_message_id = await _notify_owner_draft(did, text, has_media, urls, summary=summary, edited=True)
    return {"ok": True, "draft_id": str(did), "owner_notified": owner_message_id is not None}
