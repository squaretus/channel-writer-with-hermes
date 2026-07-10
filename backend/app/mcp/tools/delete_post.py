from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.mcp.registry import tool
from app.services import post_actions
from app.services import posts as posts_svc
from app.telegram import bot as tg_bot


@tool(category="Публикация")
async def delete_post(post: str) -> dict:
    """Удали пост из НАШЕГО канала: post — ссылка t.me/… или message_id. Метит пост deleted,
    новости-источники возвращает в оборот. Telegram не удаляет сообщения старше 48 часов."""
    from app.telegram.normalize import parse_channel_message_id

    token = settings.tg_bot_token
    channel = settings.tg_target_channel
    if not token or not channel:
        return {"ok": False, "error": "постинг не настроен (нет tg_bot_token/tg_target_channel)"}

    msg_id = parse_channel_message_id(post)
    if msg_id is None:
        return {"ok": False, "error": f"не удалось извлечь message_id из: {post!r}"}

    try:
        await tg_bot.delete_message(token, channel, msg_id)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"удаление не удалось: {e}"}

    async with SessionLocal() as session:
        row = await posts_svc.post_by_external_id(session, str(msg_id))
        if row is not None:
            row.status = "deleted"
            # вернуть все новости-источники в оборот для чистой перепубликации
            await post_actions.release_sources(session, row.id)
            await session.commit()
    return {"ok": True, "deleted_message_id": msg_id, "known_post": row is not None}
