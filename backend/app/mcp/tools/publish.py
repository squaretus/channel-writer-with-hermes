from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.mcp.helpers import (
    _channel_post_url,
    _existing_message_ids,
    _overlap_warning,
    _parse_source_ids,
    _resolve_media_path,
)
from app.mcp.registry import tool
from app.services import messages as messages_svc
from app.services import post_actions
from app.services import posts as posts_svc
from app.telegram import bot as tg_bot


@tool(category="Публикация")
async def publish(
    text: str,
    source_message_id: str | None = None,
    media_path: str | None = None,
    source_message_ids: list[str] | None = None,
    summary: str | None = None,
    topics: list[str] | None = None,
) -> dict:
    """Опубликуй НОВЫЙ пост в канал (реально шлёт ботом). Сохранённый черновик публикуй через
    approve_draft(draft_id) — перепечатка текста в publish ломает символы.
    Обязателен только text. media_path — картинка из новости; источники —
    source_message_ids=[id, ...] (пометятся posted). Для памяти ЗАПОЛНЯЙ summary (1-2 фразы) и topics
    (теги). Возвращает url поста (ссылку в отчёт бери ТОЛЬКО отсюда, сам не конструируй), external_id,
    post_id, has_media, warning (если тема уже была недавно)."""
    token = settings.tg_bot_token
    channel = settings.tg_target_channel
    if not token or not channel:
        return {"ok": False, "error": "постинг не настроен (нет tg_bot_token/tg_target_channel)"}

    from app.telegram.normalize import strip_for_channel
    text = strip_for_channel(text)  # гард: служебный CTA-хвост и строка «Источник» в канал не идут
    too_long = post_actions.channel_text_too_long(text)
    if too_long:
        return {"ok": False, "error": too_long}

    mids = _parse_source_ids(source_message_id, source_message_ids)
    async with SessionLocal() as session:
        # Мусорный/несуществующий id источника фильтруем ДО отправки: иначе FK-ошибка после
        # send откатит запись, и в канале останется пост-сирота (случилось 09.07).
        mids = await _existing_message_ids(session, mids)
        overlap = await posts_svc.overlapping_recent_post(session, topics=topics, hours=24)
    media_path = await _resolve_media_path(mids, media_path)  # не терять картинку, если агент забыл аргумент

    # Реальная отправка ботом: единый путь (рендер разметки + без обрезки длинного поста).
    try:
        sent = await tg_bot.send_post(token, channel, text, media_path=media_path)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"отправка не удалась: {e}"}

    media = (
        [{"path": media_path, "preview_url": sent.preview_url}]
        if (media_path or sent.preview_url)
        else []
    )
    result: dict = {
        "ok": True,
        "url": _channel_post_url(channel, sent.main_id),
        "external_id": sent.main_id,
        "has_media": sent.photo_id is not None,  # правда ли картинка прикреплена (для честного отчёта агента)
    }
    if overlap is not None:
        result["warning"] = _overlap_warning(overlap)
    try:
        async with SessionLocal() as session:
            post = await posts_svc.create_post(
                session, text=text, target=channel, media=media,
                external_id=sent.main_id, photo_external_id=sent.photo_id, status="posted",
                message_ids=mids, summary=summary, topics=topics,
            )
            for mid in mids:  # пометить использованными ВСЕ новости-источники
                try:
                    await messages_svc.set_message_status(session, mid, "posted")
                except ValueError:
                    pass
        result["post_id"] = str(post.id)
    except Exception as e:  # noqa: BLE001 — пост УЖЕ в канале: не терять этот факт из-за БД
        print(f"[publish] пост отправлен в канал, но запись в БД не удалась: {e}")
        result["warning"] = f"пост опубликован, но не записан в БД: {e}"
    return result
