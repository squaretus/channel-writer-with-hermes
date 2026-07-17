from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.mcp.helpers import (
    _dedup_warning,
    _existing_message_ids,
    _first_source_title,
    _notify_owner_draft,
    _parse_source_ids,
    _resolve_media_path,
    _source_urls,
)
from app.mcp.registry import MCP_PROFILE, tool
from app.models.post import Post
from app.services import event_dedup, post_actions
from app.services.agents import agent_for_mcp_profile
from app.services import posts as posts_svc
from app.services.post_style_lint import lint_post_text, validate_post_language
from app.services.research_sources import resolve_research_refs


@tool(category="Черновики/одобрение")
async def save_draft(
    text: str,
    source_message_id: str | None = None,
    media_path: str | None = None,
    source_message_ids: list[str] | None = None,
    summary: str | None = None,
    topics: list[str] | None = None,
    research_refs: list[str] | None = None,
) -> dict:
    """Сохрани ЧЕРНОВИК поста на одобрение владельца (НЕ публикует!).

    Владелец получит черновик в личку автоматически. При ok=true текущий автономный проход
    ЗАВЕРШЁН: немедленно остановись. Не вызывай после этого save_draft, get_draft, edit_draft,
    approve_draft, reject_draft или publish и не перепечатывай пост, тему либо draft_id.
    Даже owner_notified=false не разрешает дополнительные инструменты: можно лишь одной строкой
    сообщить, что авто-превью не доставлено.
    Обязателен только text — чистый текст поста. media_path — картинка из новости; источники —
    source_message_ids=[id, ...]. Для памяти ЗАПОЛНЯЙ summary (1-2 фразы) и topics (теги: люди/компании/
    темы) — по ним recent_posts/find_posts ловят дубли и связывают события. Возвращает draft_id,
    has_media (про фото — строго по этому полю), owner_notified и warning, если тема уже была
    недавно. next_action=stop — обязательное завершение текущего прохода."""
    from app.telegram.normalize import strip_for_channel

    text = strip_for_channel(text)
    too_long = post_actions.channel_text_too_long(text)
    if too_long:
        return {"ok": False, "error": too_long}
    language_errors = validate_post_language(text)
    if language_errors:
        return {
            "ok": False,
            "error": language_errors[0]["message"],
            "validation_errors": language_errors,
            "next_action": "rewrite_in_russian_then_save_once",
        }
    style_warnings = lint_post_text(text)

    mids = _parse_source_ids(source_message_id, source_message_ids)
    media_path = await _resolve_media_path(mids, media_path)
    media = [{"path": media_path}] if media_path else []
    async with SessionLocal() as session:
        mids = await _existing_message_ids(session, mids)
        dup = await posts_svc.find_recent_duplicate_draft(session, text=text, message_ids=mids)
        if dup is not None:
            return {
                "ok": True,
                "duplicate": True,
                "draft_id": str(dup.id),
                "has_media": bool(posts_svc.draft_media_path(dup)),
                "owner_notified": False,
                "next_action": "stop",
                "draft_finalized_for_this_run": True,
                "note": "идентичный черновик только что создан — не дублирую (владельцу уже отправлено)",
            }
        urls = await _source_urls(session, mids)
        refs_result = await resolve_research_refs(session, research_refs or [])
        sources = refs_result.sources
        verdict = await event_dedup.check_event(
            session,
            source_message_ids=mids,
            source_urls=[s["url"] for s in sources],
            topics=topics or [],
            title=await _first_source_title(session, mids),
            summary=summary or "",
            hours=settings.event_dedup_window_hours,
            ranker=event_dedup.live_ranker(
                session, agent_for_mcp_profile(MCP_PROFILE)
            ),
        )
        post = await posts_svc.create_post(
            session, text=text, target=(settings.tg_target_channel or ""),
            media=media, status="draft", message_ids=mids, summary=summary, topics=topics,
            research_sources=sources,
        )
    notify_urls = [s["url"] for s in sources] or urls
    owner_message_id = await _notify_owner_draft(
        post.id, text, bool(media_path), notify_urls, summary=(post.summary or "")
    )
    if owner_message_id is not None:
        try:
            async with SessionLocal() as session:
                saved = await session.get(Post, post.id)
                if saved is not None:
                    saved.owner_message_id = str(owner_message_id)
                    await session.commit()
        except Exception:  # noqa: BLE001 — owner_message_id вторичен (reply-трекинг), не рушим save_draft
            pass
    result = {
        "ok": True,
        "draft_id": str(post.id),
        "has_media": bool(media_path),
        "media_path": media_path,
        "owner_notified": owner_message_id is not None,
        "next_action": "stop",
        "draft_finalized_for_this_run": True,
    }
    if verdict.duplicate:
        result["warning"] = _dedup_warning(verdict)
    if style_warnings:
        result["style_warnings"] = style_warnings
    if not topics:
        result["memory_warning"] = "topics пустые — recent_posts/find_posts хуже ловят дубли"
    return result
