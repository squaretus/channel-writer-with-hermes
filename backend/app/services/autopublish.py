"""Единая транзакционная граница автопубликации исследованного поста.

Источники собираются одним путём через ``render_public_post``. Рельс минимум: единственный
контент-блок — дедуп «тот же материал» (event_dedup). Тему, длину, структуру и стиль решает агент."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from app.services import event_dedup
from app.services.research_sources import render_source_footer


def posting_configuration_error(
    *, autopublish_enabled: bool, bot_token: str, target_channel: str
) -> str | None:
    if not target_channel:
        return "постинг не настроен (нет tg_target_channel)"
    if autopublish_enabled and not bot_token:
        return "постинг не настроен (нет tg_bot_token)"
    return None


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
    evidence: list[dict] | None = None,  # принимается для совместимости, больше не проверяется
    media_path: str | None = None,
    image_ref: str | None = None,
    run_id: str | None = None,
    rationale: str = "",
) -> dict:
    """Транзакционная граница автопубликации: разрешить источники, проверить дубль, зарезервировать
    Post(publishing, autopublish_key), отправить РОВНО один публичный пост, отметить статусы. DM не шлём.

    `run_id` — открытый редакционный проход (`editorial_feed`). Успешная публикация его закрывает.
    Единственный контент-блок — дубль того же материала (event_dedup)."""
    from app.config import settings
    from app.database import SessionLocal
    from app.mcp.helpers import (
        _channel_post_url,
        _existing_message_ids,
        _first_source_title,
        _parse_source_ids,
        _resolve_media_path,
    )
    from app.models.editorial_run import EditorialRun
    from app.models.post import Post
    from app.services import editorial_runs
    from app.services.editorial_control import editorial_enabled
    from app.services import messages as messages_svc
    from app.services import posts as posts_svc
    from app.services.research_sources import resolve_research_refs
    from app.telegram.normalize import strip_for_channel

    enabled, disabled_reason = await editorial_enabled()
    if not enabled:
        return {
            "ok": False,
            "error": f"редактор остановлен: {disabled_reason or 'отключён владельцем'}",
            "next_action": "stop_without_post",
            "outcome": "editorial_disabled",
        }

    channel = settings.tg_target_channel
    config_error = posting_configuration_error(
        autopublish_enabled=settings.tg_autopublish_enabled,
        bot_token=settings.tg_bot_token,
        target_channel=channel,
    )
    if config_error:
        return {"ok": False, "error": config_error}

    body = strip_for_channel(text or "")
    mids = _parse_source_ids(None, source_message_ids)

    async with SessionLocal() as session:
        # run нужен только как запись прохода для экрана «Прогоны». Закрытый проход больше НЕ блокирует
        # (один пост в час держит крон, а не БД): второй идентичный пост отсечёт дедуп по posted.
        run = await editorial_runs.run_by_id(session, run_id) if run_id else None
        if run is None:
            return {
                "ok": False,
                "error": "нужен run_id: начни проход с editorial_feed",
                "next_action": "stop_without_post",
                "outcome": "no_run",
            }
        await editorial_runs.record_attempt(session, run, message_ids=mids, rationale=rationale)

    async def _reject(outcome: str, payload: dict) -> dict:
        async with SessionLocal() as session:
            r = await editorial_runs.run_by_id(session, run_id)
            if r is not None:
                await editorial_runs.record_rejection(session, r, outcome=outcome,
                                                      detail=str(payload.get("error", ""))[:500])
        return payload

    generated_media: dict | None = None
    if image_ref and media_path:
        return await _reject("invalid_image_receipt", {
            "ok": False,
            "error": "image_ref и media_path нельзя передавать одновременно",
            "next_action": "stop_without_post",
            "outcome": "invalid_image_receipt",
        })
    if image_ref:
        from app.services.editorial_images import ImageReceiptError, resolve_image_ref

        try:
            async with SessionLocal() as session:
                media_path, generated_media = await resolve_image_ref(
                    session, run_id=run.id, image_ref=image_ref
                )
        except ImageReceiptError as exc:
            return await _reject("invalid_image_receipt", {
                "ok": False,
                "error": str(exc),
                "next_action": "stop_without_post",
                "outcome": "invalid_image_receipt",
            })
    else:
        from app.services.editorial_images import is_generated_path

        if is_generated_path(media_path, settings.editorial_generated_media_dir):
            return await _reject("invalid_image_receipt", {
                "ok": False,
                "error": "generated media требует доверенный image_ref",
                "next_action": "stop_without_post",
                "outcome": "invalid_image_receipt",
            })

    async with SessionLocal() as session:
        mids = await _existing_message_ids(session, mids)
        refs_result = await resolve_research_refs(session, research_refs or [])
        sources = refs_result.sources
        verdict = await event_dedup.check_event(
            session,
            source_message_ids=mids,
            source_urls=[s["url"] for s in sources],
            topics=topics or [],
            title=await _first_source_title(session, mids),
            summary=summary,
            hours=settings.event_dedup_window_hours,
            ranker=event_dedup.live_ranker(session, "editorial"),
        )

    async with SessionLocal() as session:
        await editorial_runs.record_dedup(session, run_id, verdict.status)

    # media: явный web-путь → картинка источника → картинка входной новости
    if not media_path:
        media_path = next((s["media_path"] for s in sources if s.get("media_path")), None)
    media_path = await _resolve_media_path(mids, media_path)

    if verdict.duplicate:
        return await _reject("duplicate_event", {
            "ok": False,
            "error": f"этот материал уже опубликован ({event_dedup.REASON_LABELS[verdict.reason]})",
            "next_action": "stop_without_post",
            "outcome": "duplicate_event",
            "reason": verdict.reason,
            "matched_post_id": verdict.matched_post_id,
            "matched_post_url": verdict.matched_post_url,
            "similarity": verdict.similarity,
        })

    if not settings.tg_autopublish_enabled:
        # Shadow: выбор/research/дедуп отработали, но пост в канал НЕ уходит. next_action обязателен —
        # без него ok=True читается как «опубликовано».
        async with SessionLocal() as session:
            r = await editorial_runs.run_by_id(session, run_id)
            if r is not None:
                r.shadow_preview_text = body
                r.shadow_preview_sources = sources
                r.shadow_preview_media_path = media_path or ""
                await editorial_runs.close_published(session, r, post_id=None)
                r.outcome = "shadow_would_publish"
                await session.commit()
        return {
            "ok": True,
            "outcome": "shadow_would_publish",
            "shadow": True,
            "next_action": "stop_without_post",
            "note": "TG_AUTOPUBLISH_ENABLED=false — пост не отправлен (shadow)",
            "image_ref": image_ref,
        }

    key = _autopublish_key(body, [s["url"] for s in sources])
    public_text = render_public_post(body, sources)

    # создать строку поста ДО отправки (status=publishing), чтобы факт публикации не потерять
    async with SessionLocal() as session:
        post = await posts_svc.create_post(
            session, text=body, target=channel, status="publishing",
            message_ids=mids, summary=summary, topics=topics,
            research_sources=sources, autopublish_key=key,
            editorial_run_id=run.id,
        )
    post_id = post.id

    try:
        sent = await _send_to_channel(public_text, media_path)
    except Exception as e:  # noqa: BLE001 — отправка не удалась: пост НЕ помечаем posted
        async with SessionLocal() as session:
            p = await session.get(Post, post_id)
            if p is not None:
                p.status = "failed"
                # Ключ идемпотентности освобождаем: он бронирует ОПУБЛИКОВАННЫЙ текст. Оставшись
                # занятым после сбоя сети, он навсегда возвращал «уже опубликован» на повтор той же
                # темы — чужой сбой делал материал непубликуемым.
                p.autopublish_key = None
                p.editorial_run_id = None
                await session.commit()
        return await _reject("publish_failed", {
            "ok": False, "error": f"отправка не удалась: {e}",
            "next_action": "stop_without_post", "outcome": "publish_failed",
        })

    result: dict = {
        "ok": True,
        "outcome": "published",
        "url": _channel_post_url(channel, sent.main_id),
        "external_id": sent.main_id,
        "has_media": sent.photo_id is not None,
    }
    try:
        async with SessionLocal() as session:
            p = await session.get(Post, post_id)
            p.status = "posted"
            # posted_at = момент выхода в канал, а не резервирования строки. По нему фильтруют
            # recent_posts и окно event-дедупа.
            p.posted_at = datetime.now(timezone.utc)
            p.external_id = sent.main_id
            p.photo_external_id = sent.photo_id
            p.media = (
                [{"path": media_path, "preview_url": sent.preview_url, **(generated_media or {})}]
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
    # Пост вышел → проход закрыт. Закрываем ДАЖЕ если фиксация поста в БД сорвалась — в канале он есть.
    try:
        async with SessionLocal() as session:
            r = await session.get(EditorialRun, run.id)
            if r is not None:
                await editorial_runs.close_published(session, r, post_id=post_id)
    except Exception as e:  # noqa: BLE001 — не рушим ответ из-за учёта прохода
        print(f"[autopublish] не удалось закрыть редакционный проход: {e}")
        result["post_id"] = str(post_id)
    return result
