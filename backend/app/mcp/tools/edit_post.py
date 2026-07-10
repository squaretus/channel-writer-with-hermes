from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.mcp.helpers import _post_preview_url
from app.mcp.registry import tool
from app.services import posts as posts_svc
from app.telegram import bot as tg_bot


@tool(category="Публикация")
async def edit_post(post: str, text: str | None = None, media_path: str | None = None) -> dict:
    """Обнови опубликованный пост: post — ссылка t.me/… или message_id, text — новый текст/подпись,
    media_path — заменить картинку (только если она уже есть; добавить в текстовый пост нельзя —
    delete_post + publish). Перед правкой картинки вызови get_post_info. Возвращает changed."""
    import os

    from app.telegram.bot import md_to_html
    from app.telegram.normalize import parse_channel_message_id, strip_for_channel

    token = settings.tg_bot_token
    channel = settings.tg_target_channel
    if not token or not channel:
        return {"ok": False, "error": "постинг не настроен (нет tg_bot_token/tg_target_channel)"}
    if text is None and media_path is None:
        return {"ok": False, "error": "нечего менять: передай text и/или media_path"}

    given_id = parse_channel_message_id(post)
    if given_id is None:
        return {"ok": False, "error": f"не удалось извлечь message_id из: {post!r}"}

    async with SessionLocal() as session:
        row = await posts_svc.post_by_any_message_id(session, str(given_id))
    main_id = int(row.external_id) if row and row.external_id else given_id
    photo_id = int(row.photo_external_id) if row and row.photo_external_id else None
    short_caption = photo_id is not None and photo_id == main_id  # фото+подпись одним сообщением
    preview_url = _post_preview_url(row) if row else None          # пост одним сообщением с картинкой-превью
    new_text = strip_for_channel(text) if text is not None else None
    changed: list[str] = []

    # 1) Заменить картинку.
    if media_path is not None:
        if not os.path.isfile(media_path):
            return {"ok": False, "error": f"файл картинки не найден: {media_path}"}
        if photo_id is not None:
            # Обычное фото-сообщение → editMessageMedia. У короткого фото+подпись передаём подпись, иначе пропадёт.
            caption = md_to_html(new_text if new_text is not None else (row.text if row else "")) if short_caption else None
            try:
                await tg_bot.edit_message_media(token, channel, photo_id, media_path, caption=caption)
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": f"замена картинки не удалась: {e}"}
            changed.append("image")
            if short_caption and new_text is not None:
                changed.append("text")
        elif preview_url is not None or row is None:
            # Пост-с-превью (картинка сверху) → перезалить на публичный хост + editMessageText с новым превью.
            new_preview = await tg_bot.upload_image_public(media_path)
            if not new_preview:
                return {"ok": False, "error": "не удалось залить новую картинку на публичный хост"}
            body = md_to_html(new_text if new_text is not None else (row.text if row else ""))
            try:
                await tg_bot.edit_message_text(token, channel, main_id, body, parse_mode="HTML", link_preview_url=new_preview)
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": f"замена картинки не удалась: {e}"}
            preview_url = new_preview
            changed.append("image")
            if new_text is not None:
                changed.append("text")
        else:
            return {"ok": False, "error": "у поста нет картинки — в текстовый пост её не добавить; "
                    "чтобы добавить, удали пост (delete_post) и опубликуй заново (publish)"}

    # 2) Обновить текст (если ещё не обновлён вместе с картинкой выше). Для поста-с-превью сохраняем картинку:
    # uguu-ссылка могла протухнуть → перезаливаем локальный файл, чтобы картинка не пропала при правке.
    if new_text is not None and "text" not in changed:
        lp = preview_url
        if preview_url is not None:
            local = posts_svc.draft_media_path(row) if row else None
            if local and os.path.isfile(local):
                fresh = await tg_bot.upload_image_public(local)
                if fresh:
                    lp = preview_url = fresh
        try:
            await tg_bot.edit_post(token, channel, main_id, new_text, link_preview_url=lp)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"обновление текста не удалось: {e}"}
        changed.append("text")

    # 3) Синхронизировать БД.
    if row is not None and (new_text is not None or media_path is not None):
        async with SessionLocal() as session:
            r = await posts_svc.post_by_any_message_id(session, str(given_id))
            if r is not None:
                if new_text is not None:
                    r.text = new_text
                if media_path is not None:
                    r.media = [{"path": media_path, "preview_url": preview_url}]
                await session.commit()

    return {"ok": True, "edited_message_id": main_id, "changed": changed, "known_post": row is not None}
