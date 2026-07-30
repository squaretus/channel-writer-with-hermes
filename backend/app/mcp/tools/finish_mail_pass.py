from __future__ import annotations

from uuid6 import uuid7

from app.database import SessionLocal
from app.mcp.registry import tool

_OUTCOMES = {"queued", "nothing_new", "blocked"}


@tool(category="Почта")
async def finish_mail_pass(outcome: str, rationale: str = "") -> dict:
    """Заверши недельный разбор почты осознанным решением. outcome: queued (что-то положил в
    очередь) | nothing_new (нечего предлагать) | blocked (не смог). Вызывай ОДИН раз в конце."""
    if outcome not in _OUTCOMES:
        return {"ok": False, "error": f"outcome должен быть одним из {sorted(_OUTCOMES)}"}
    async with SessionLocal() as session:
        from app.models.mail_sync_run import MailSyncRun

        session.add(
            MailSyncRun(
                id=uuid7(), account_id=None, phase="pass", status=outcome,
                error=(rationale or "")[:2000],
            )
        )
        await session.commit()
    return {"ok": True, "outcome": outcome}
