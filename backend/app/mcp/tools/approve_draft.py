from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.mcp.helpers import _channel_post_url, _resolve_draft, _resolve_media_path, _send_to_channel
from app.mcp.registry import tool
from app.services import messages as messages_svc
from app.services import posts as posts_svc


@tool(category="Черновики/одобрение")
async def approve_draft(draft_id: str | None = None) -> dict:
    """Опубликуй черновик в канал (владелец одобрил): публикуется СОХРАНЁННЫЙ текст, ничего
    перепечатывать не нужно. draft_id — какой (без него — последний). Возвращает url поста —
    ссылку в отчёт бери ТОЛЬКО отсюда."""
    if not settings.tg_bot_token or not settings.tg_target_channel:
        return {"ok": False, "error": "постинг не настроен"}
    async with SessionLocal() as session:
        draft, err = await _resolve_draft(session, draft_id)
        if draft is None:
            return {"ok": False, "error": err}
        mids = await posts_svc.post_source_ids(session, draft.id)
        media_path = posts_svc.draft_media_path(draft)
        if not media_path and mids:  # не терять картинку из исходной новости
            media_path = await _resolve_media_path(mids, None)
        try:
            sent = await _send_to_channel(draft.text, media_path)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"отправка не удалась: {e}"}
        from datetime import datetime, timezone
        draft.status = "posted"
        draft.posted_at = datetime.now(timezone.utc)  # момент реальной публикации (для окна recent_posts)
        draft.external_id = sent.main_id
        draft.photo_external_id = sent.photo_id
        if sent.preview_url:  # пост одним сообщением с картинкой-превью — сохраним url для будущей правки
            draft.media = [{"path": media_path, "preview_url": sent.preview_url}]
        for mid in mids:  # пометить использованными ВСЕ новости-источники
            try:
                await messages_svc.set_message_status(session, mid, "posted")
            except ValueError:
                pass
        await session.commit()
    return {"ok": True, "url": _channel_post_url(settings.tg_target_channel, sent.main_id),
            "external_id": sent.main_id, "post_id": str(draft.id)}
