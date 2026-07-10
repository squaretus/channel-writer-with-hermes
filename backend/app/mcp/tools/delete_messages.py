from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.mcp.registry import tool
from app.services import messages as messages_svc


@tool(category="Сбор/лента")
async def delete_messages(message_ids: list[str]) -> dict:
    """УДАЛИ новости из базы НАСОВСЕМ (списком, групповая операция). Удаление безвозвратно —
    чтобы просто убрать из ленты, обычно правильнее set_status rejected/archived.
    Новость-источник поста не удаляется (сначала delete_post — источники вернутся в pending).
    Возвращает {ok, deleted, errors[]} — errors по каждой неудачной."""
    raw_ids = [r for r in (message_ids or []) if r]
    if not raw_ids:
        return {"ok": False, "deleted": 0, "errors": ["не передан message_ids"]}

    deleted = 0
    errors: list[str] = []
    seen: set[uuid.UUID] = set()
    async with SessionLocal() as session:
        for raw in raw_ids:
            try:
                mid = uuid.UUID(str(raw))
            except ValueError:
                errors.append(f"{raw}: неверный message_id")
                continue
            if mid in seen:  # дубль в списке — не считаем дважды
                continue
            seen.add(mid)
            try:
                ok = await messages_svc.delete_message(session, mid)
            except ValueError as e:  # guard: новость — источник поста
                errors.append(f"{raw}: {e}")
                continue
            if ok:
                deleted += 1
            else:
                errors.append(f"{raw}: новость не найдена")
    return {"ok": not errors, "deleted": deleted, "errors": errors}
