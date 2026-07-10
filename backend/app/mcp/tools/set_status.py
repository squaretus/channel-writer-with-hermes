from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.mcp.registry import tool
from app.services import messages as messages_svc


@tool(category="Сбор/лента")
async def set_status(
    status: str,
    message_id: str | None = None,
    message_ids: list[str] | None = None,
) -> dict:
    """Смени статус новостей вручную: pending (вернуть в оборот) | rejected (не интересна) |
    archived (в архив, кандидат на ретро). ГРУППОВАЯ операция: несколько новостей — одним вызовом
    через message_ids=[id, ...] (одну можно через message_id). posted ставит только система;
    posted → pending разрешено. Возвращает {ok, updated, errors[]} — errors по каждой неудачной."""
    if status not in messages_svc.VALID_STATUSES:
        return {
            "ok": False, "updated": 0,
            "errors": [f"недопустимый статус: {status!r} (ожидался один из {messages_svc.VALID_STATUSES})"],
        }
    raw_ids = [r for r in [message_id, *(message_ids or [])] if r]
    if not raw_ids:
        return {"ok": False, "updated": 0, "errors": ["не передан message_id/message_ids"]}

    updated = 0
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
                msg = await messages_svc.apply_manual_status(session, mid, status)
            except ValueError as e:
                errors.append(f"{raw}: {e}")
                continue
            if msg is None:
                errors.append(f"{raw}: новость не найдена")
            else:
                updated += 1
    return {"ok": not errors, "updated": updated, "errors": errors}
