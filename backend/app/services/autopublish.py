"""Единая транзакционная граница проверки и автопубликации исследованного поста.

Task 5 вводит публичный renderer источников; guarded-publish (идемпотентность, дедуп, отправка
ботом, отметка статусов) добавляет Task 6. И ``approve_draft``, и автономная публикация обязаны
слать РОВНО результат ``render_public_post`` — источники собираются одним путём."""
from __future__ import annotations

import hashlib

from app.services import event_dedup
from app.services.research_sources import render_source_footer

# style-only ошибки, исправимые одним переписыванием; source/дубль — не исправимы rewrite'ом
_REWRITABLE = {
    "too_short", "too_long", "too_few_paragraphs", "visible_scaffold",
    "too_many_bold", "broken_unicode", "non_russian_text",
}

# Что именно совпало — агент должен понимать причину, а не получать голое «дубль».
_DEDUP_REASONS = {
    "same_source": "та же новость-источник",
    "same_url": "та же статья",
    "same_event": "то же событие",
}


async def _first_source_title(session, mids: list) -> str:
    """Заголовок главной новости-источника — та же логика, что у `create_post` для `Post.title`,
    чтобы дедуп сравнивал кандидата с постами по одинаково собранному тексту."""
    from app.models.message import Message

    if not mids:
        return ""
    src = await session.get(Message, mids[0])
    return (src.title if src else "") or ""


def render_public_post(text: str, sources: list[dict]) -> str:
    """Публичный текст поста = тело + компактная кликабельная строка источников."""
    body = (text or "").rstrip()
    if not sources:
        return body
    return f"{body}\n\n{render_source_footer(sources)}"


def _autopublish_key(normalized_text: str, source_urls: list[str]) -> str:
    payload = (normalized_text or "").strip() + "\n" + "\n".join(sorted(source_urls))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def _send_to_channel(text: str, media_path: str | None):
    """Граница: отправить готовый публичный текст в целевой канал ботом (ровно один пост)."""
    from app.config import settings
    from app.telegram import bot as tg_bot

    return await tg_bot.send_post(
        settings.tg_bot_token, settings.tg_target_channel, text, media_path=media_path
    )


async def publish_researched(
    *,
    text: str,
    source_message_ids: list[str],
    research_refs: list[str],
    summary: str,
    topics: list[str],
    media_path: str | None = None,
) -> dict:
    """Транзакционная граница автопубликации: разрешить источники, проверить gate/дубль, зарезервировать
    Post(publishing, autopublish_key), отправить РОВНО один публичный пост, отметить статусы. DM не шлём."""
    from sqlalchemy.exc import IntegrityError

    from app.config import settings
    from app.database import SessionLocal
    from app.mcp.helpers import _channel_post_url, _existing_message_ids, _parse_source_ids, _resolve_media_path
    from app.models.post import Post
    from app.services import messages as messages_svc
    from app.services import posts as posts_svc
    from app.services.post_style_lint import validate_autopost
    from app.services.research_sources import resolve_research_refs
    from app.telegram.normalize import strip_for_channel

    channel = settings.tg_target_channel
    if not settings.tg_bot_token or not channel:
        return {"ok": False, "error": "постинг не настроен (нет tg_bot_token/tg_target_channel)"}

    body = strip_for_channel(text or "")
    mids = _parse_source_ids(None, source_message_ids)

    async with SessionLocal() as session:
        mids = await _existing_message_ids(session, mids)
        refs_result = await resolve_research_refs(session, research_refs or [])
        sources = refs_result.sources
        verdict = await event_dedup.check_event(
            session,
            source_message_ids=mids,
            source_urls=[s["url"] for s in sources],
            title=await _first_source_title(session, mids),
            summary=summary,
            hours=settings.event_dedup_window_hours,
            ranker=event_dedup.live_ranker(session),
        )

    # media: явный web-путь → картинка источника → картинка входной новости
    if not media_path:
        media_path = next((s["media_path"] for s in sources if s.get("media_path")), None)
    media_path = await _resolve_media_path(mids, media_path)

    validation = validate_autopost(
        body, sources,
        min_chars=settings.tg_autopublish_min_chars,
        max_chars=settings.tg_autopublish_max_chars,
        require_two_domains=settings.tg_autopublish_require_two_domains,
    )
    if not validation.ok:
        codes = {e["code"] for e in validation.errors}
        next_action = "rewrite_once" if codes <= _REWRITABLE else "stop_without_post"
        outcome = "insufficient_sources" if (codes & {"insufficient_source_domains", "telegram_source"}) else "quality_gate_failed"
        return {"ok": False, "errors": validation.errors, "next_action": next_action, "outcome": outcome}

    if verdict.duplicate:
        return {
            "ok": False,
            "error": f"этот инфоповод уже опубликован ({_DEDUP_REASONS[verdict.reason]})",
            "next_action": "stop_without_post",
            "outcome": "duplicate_event",
            "reason": verdict.reason,
            "matched_post_id": verdict.matched_post_id,
            "similarity": verdict.similarity,
        }

    if not settings.tg_autopublish_enabled:
        # Shadow-режим: выбор/research/валидация выполнены, но пост в канал НЕ уходит.
        return {
            "ok": True,
            "outcome": "shadow_would_publish",
            "shadow": True,
            "warnings": [w["code"] for w in validation.warnings],
            "note": "TG_AUTOPUBLISH_ENABLED=false — пост не отправлен (shadow)",
        }

    key = _autopublish_key(body, [s["url"] for s in sources])
    public_text = render_public_post(body, sources)

    # зарезервировать пост под ключ ДО внешнего вызова (идемпотентность через unique-constraint)
    try:
        async with SessionLocal() as session:
            post = await posts_svc.create_post(
                session, text=body, target=channel, status="publishing",
                message_ids=mids, summary=summary, topics=topics,
                research_sources=sources, autopublish_key=key,
            )
        post_id = post.id
    except IntegrityError:
        return {"ok": False, "error": "этот пост уже опубликован (autopublish_key)", "next_action": "stop_without_post", "outcome": "duplicate_topic"}

    try:
        sent = await _send_to_channel(public_text, media_path)
    except Exception as e:  # noqa: BLE001 — отправка не удалась: пост НЕ помечаем posted
        async with SessionLocal() as session:
            p = await session.get(Post, post_id)
            if p is not None:
                p.status = "failed"
                await session.commit()
        return {"ok": False, "error": f"отправка не удалась: {e}", "next_action": "stop_without_post", "outcome": "publish_failed"}

    result: dict = {
        "ok": True,
        "outcome": "published",
        "url": _channel_post_url(channel, sent.main_id),
        "external_id": sent.main_id,
        "has_media": sent.photo_id is not None,
        "warnings": [w["code"] for w in validation.warnings],
    }
    try:
        async with SessionLocal() as session:
            p = await session.get(Post, post_id)
            p.status = "posted"
            p.external_id = sent.main_id
            p.photo_external_id = sent.photo_id
            p.media = (
                [{"path": media_path, "preview_url": sent.preview_url}]
                if (media_path or sent.preview_url) else []
            )
            await session.commit()
            for mid in mids:
                try:
                    await messages_svc.set_message_status(session, mid, "posted")
                except ValueError:
                    pass
        result["post_id"] = str(post_id)
    except Exception as e:  # noqa: BLE001 — пост УЖЕ в канале: факт не теряем, ключ не переиспользуем
        print(f"[autopublish] пост отправлен, но фиксация в БД не удалась: {e}")
        result["warning"] = f"пост опубликован, но не дописан в БД: {e}"
        result["post_id"] = str(post_id)
    return result
