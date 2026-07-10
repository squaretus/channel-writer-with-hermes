from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _post_layout, _post_preview_url
from app.mcp.registry import tool
from app.services import posts as posts_svc


@tool(category="Публикация")
async def get_post_info(post: str) -> dict:
    """Структура опубликованного поста перед правкой (вызывай ПЕРЕД edit_post картинки):
    layout (photo+caption | photo+text | text-only), has_photo, can_edit_image, external_id,
    photo_external_id, text. post — ссылка t.me/… или message_id."""
    from app.telegram.normalize import parse_channel_message_id

    given_id = parse_channel_message_id(post)
    if given_id is None:
        return {"ok": False, "error": f"не удалось извлечь message_id из: {post!r}"}
    async with SessionLocal() as session:
        row = await posts_svc.post_by_any_message_id(session, str(given_id))
    layout = _post_layout(row)
    has_image = bool(row and (row.photo_external_id or _post_preview_url(row)))  # фото-сообщение ИЛИ картинка-превью
    return {
        "ok": True,
        "known": row is not None,
        "external_id": (row.external_id if row else str(given_id)),
        "photo_external_id": (row.photo_external_id if row else None),
        "layout": layout,
        "has_photo": has_image if row else None,
        "can_edit_image": has_image if row else None,  # у поста-с-превью картинку тоже можно заменить (edit_post)
        "status": (row.status if row else None),
        "text": (row.text if row else None),
    }
