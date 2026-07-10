from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.mcp.registry import tool
from app.services import soul as soul_svc


@tool(category="Персона")
async def edit_soul(content: str) -> dict:
    """Замени свою персону (SOUL.md) целиком новым текстом. СНАЧАЛА покажи владельцу вариант и дождись
    согласия. Правка применится со СЛЕДУЮЩЕЙ сессии (не в этом разговоре). Сохраняется версия — владелец
    может откатить из веба. Лимит 20000 символов. Ошибка валидации → {ok: false, error}."""
    async with SessionLocal() as session:
        try:
            v = await soul_svc.write_soul(session, settings.hermes_soul_path, content, author="agent")
        except soul_svc.SoulError as e:
            return {"ok": False, "error": str(e)}
    return {"ok": True, "char_count": v.char_count, "note": "применится со следующей сессии агента"}
