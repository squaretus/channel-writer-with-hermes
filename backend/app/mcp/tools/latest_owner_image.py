from __future__ import annotations

from app.config import settings
from app.mcp.helpers import _newest_image
from app.mcp.registry import tool


@tool(category="Публикация")
async def latest_owner_image() -> dict:
    """Путь к последней картинке, присланной владельцем боту в чат. Владелец прислал фото для
    поста → возьми media_path отсюда → publish/edit_post. Не подставляй старую, если свежую
    не присылали. Нет картинок → ok=false."""
    import os
    import time

    path = _newest_image(settings.owner_images_dir)
    if not path:
        return {"ok": False, "error": "нет присланных владельцем картинок в чат"}
    try:
        age = int(time.time() - os.path.getmtime(path))
    except OSError:
        age = None
    return {"ok": True, "media_path": path, "filename": os.path.basename(path), "age_seconds": age}
