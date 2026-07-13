from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.mcp.helpers import (
    _existing_message_ids,
    _notify_owner_draft,
    _overlap_warning,
    _parse_source_ids,
    _resolve_media_path,
    _source_urls,
)
from app.mcp.registry import tool
from app.services import post_actions
from app.services import posts as posts_svc
from app.services.post_style_lint import lint_post_text


@tool(category="Черновики/одобрение")
async def save_draft(
    text: str,
    source_message_id: str | None = None,
    media_path: str | None = None,
    source_message_ids: list[str] | None = None,
    summary: str | None = None,
    topics: list[str] | None = None,
) -> dict:
    """Сохрани ЧЕРНОВИК поста на одобрение владельца (НЕ публикует!).

    Владелец получит черновик в личку АВТОМАТИЧЕСКИ — НЕ перепечатывай пост, отчитайся коротко
    (тема, draft_id, картинка по has_media). Дальше: «ок» → approve_draft(draft_id),
    правки → edit_draft, отказ → reject_draft.
    Обязателен только text — чистый текст поста. media_path — картинка из новости; источники —
    source_message_ids=[id, ...]. Для памяти ЗАПОЛНЯЙ summary (1-2 фразы) и topics (теги: люди/компании/
    темы) — по ним recent_posts/find_posts ловят дубли и связывают события. Возвращает draft_id,
    has_media (про фото — строго по этому полю), owner_notified (false → покажи пост владельцу сам) и
    warning, если тема уже была недавно."""
    from app.telegram.normalize import strip_for_channel

    # Черновик = ровно то, что уйдёт в канал: без CTA-хвоста и строки «Источник»
    # (источники храним в post_sources, владельцу их шлёт служебное сообщение).
    text = strip_for_channel(text)
    too_long = post_actions.channel_text_too_long(text)
    if too_long:
        return {"ok": False, "error": too_long}
    style_warnings = lint_post_text(text)

    mids = _parse_source_ids(source_message_id, source_message_ids)
    media_path = await _resolve_media_path(mids, media_path)  # не терять картинку, если агент забыл аргумент
    media = [{"path": media_path}] if media_path else []
    async with SessionLocal() as session:
        mids = await _existing_message_ids(session, mids)  # мусорный id → не ронять запись FK-ошибкой
        # Идемпотентность: слабая модель в одном прогоне зовёт save_draft дважды подряд → без этого
        # два одинаковых черновика + два превью владельцу. Дубль по источникам/тексту → отдаём старый.
        dup = await posts_svc.find_recent_duplicate_draft(session, text=text, message_ids=mids)
        if dup is not None:
            return {
                "ok": True,
                "duplicate": True,
                "draft_id": str(dup.id),
                "has_media": bool(posts_svc.draft_media_path(dup)),
                "owner_notified": False,
                "note": "идентичный черновик только что создан — не дублирую (владельцу уже отправлено)",
            }
        urls = await _source_urls(session, mids)
        overlap = await posts_svc.overlapping_recent_post(session, topics=topics, hours=24)
        post = await posts_svc.create_post(
            session, text=text, target=(settings.tg_target_channel or ""),
            media=media, status="draft", message_ids=mids, summary=summary, topics=topics,
        )
    notified = await _notify_owner_draft(
        post.id, text, bool(media_path), urls, summary=(post.summary or "")
    )
    result = {
        "ok": True,
        "draft_id": str(post.id),
        "has_media": bool(media_path),
        "media_path": media_path,
        "owner_notified": notified,
    }
    if overlap is not None:
        result["warning"] = _overlap_warning(overlap)
    if style_warnings:
        result["style_warnings"] = style_warnings
    if not topics:
        result["memory_warning"] = "topics пустые — recent_posts/find_posts хуже ловят дубли"
    return result
