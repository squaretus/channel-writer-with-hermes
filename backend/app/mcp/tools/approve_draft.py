from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.mcp.helpers import (
    _channel_post_url,
    _dedup_warning,
    _resolve_draft,
    _resolve_media_path,
    _send_to_channel,
    _source_urls,
)
from app.mcp.registry import MCP_PROFILE, tool
from app.services.agents import agent_for_mcp_profile
from app.services import event_dedup
from app.services import messages as messages_svc
from app.services import posts as posts_svc
from app.services.autopublish import render_public_post


@tool(category="Черновики/одобрение")
async def approve_draft(draft_id: str | None = None, force: bool = False) -> dict:
    """Опубликуй черновик в канал (владелец одобрил): публикуется СОХРАНЁННЫЙ текст, ничего
    перепечатывать не нужно. draft_id — какой (без него — последний). Если указан устаревший id, а есть
    более новый черновик — вернётся ошибка с latest_draft_id; публикация именно старого — только с
    force=true. Строку источников добавляет backend. Возвращает url поста — ссылку в отчёт бери ТОЛЬКО отсюда."""
    if not settings.tg_bot_token or not settings.tg_target_channel:
        return {"ok": False, "error": "постинг не настроен"}
    async with SessionLocal() as session:
        draft, err = await _resolve_draft(session, draft_id)
        if draft is None:
            return {"ok": False, "error": err}
        if draft_id and not force:
            latest = await posts_svc.latest_draft(session)
            if latest is not None and str(latest.id) != str(draft.id):
                return {
                    "ok": False,
                    "error": "выбран устаревший черновик",
                    "requested_draft_id": str(draft.id),
                    "latest_draft_id": str(latest.id),
                    "next_action": "get_latest_or_confirm_force",
                }
        mids = await posts_svc.post_source_ids(session, draft.id)
        media_path = posts_svc.draft_media_path(draft)
        if not media_path and mids:
            media_path = await _resolve_media_path(mids, None)
        sources = list(draft.research_sources or [])
        if not sources:
            # backward-compat: у старого черновика нет research_sources → собрать футер из
            # URL сообщений-источников (как в превью владельцу), отфильтровав Telegram-ссылки.
            from urllib.parse import urlparse

            from app.telegram.normalize import is_telegram_url

            for url in await _source_urls(session, mids):
                if not url or is_telegram_url(url):
                    continue
                host = urlparse(url).netloc.lower()
                host = host[4:] if host.startswith("www.") else host
                sources.append({"url": url, "title": host or url})
        # Одобрение — последний путь в канал. Дедуп здесь предупреждает, а не блокирует: владелец
        # уже сказал «да», он и есть последняя инстанция (в отличие от автономного cron).
        verdict = await event_dedup.check_event(
            session,
            source_message_ids=mids,
            source_urls=[s["url"] for s in sources if s.get("url")],
            topics=draft.topics or [],
            title=draft.title or "",
            summary=draft.summary or "",
            hours=settings.event_dedup_window_hours,
            ranker=event_dedup.live_ranker(
                session, agent_for_mcp_profile(MCP_PROFILE)
            ),
        )
        public_text = render_public_post(draft.text, sources)
        try:
            sent = await _send_to_channel(public_text, media_path)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"отправка не удалась: {e}"}
        from datetime import datetime, timezone
        draft.status = "posted"
        draft.posted_at = datetime.now(timezone.utc)
        draft.external_id = sent.main_id
        draft.photo_external_id = sent.photo_id
        if sent.preview_url:
            draft.media = [{"path": media_path, "preview_url": sent.preview_url}]
        for mid in mids:
            try:
                await messages_svc.set_message_status(session, mid, "posted")
            except ValueError:
                pass
        await session.commit()
    result = {"ok": True, "url": _channel_post_url(settings.tg_target_channel, sent.main_id),
              "external_id": sent.main_id, "post_id": str(draft.id)}
    if verdict.duplicate:
        result["warning"] = _dedup_warning(verdict)
    return result
