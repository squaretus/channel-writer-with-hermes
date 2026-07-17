from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool
from app.services import editorial_runs
from app.services.editorial_control import get_control


@tool(category="Управление редактором")
async def get_editorial_status() -> dict:
    """Покажи kill switch и текущий/последний часовой редакционный slot."""
    async with SessionLocal() as session:
        control = await get_control(session)
        runs = await editorial_runs.recent_runs(session, limit=1)
        latest = await editorial_runs.run_output(session, runs[0], detail=False) if runs else None
    if latest:
        latest = {key: (str(value) if key in {"id", "post_id"} and value else value) for key, value in latest.items()}
        for key in ("slot_started_at", "opened_at", "closed_at"):
            if latest.get(key):
                latest[key] = latest[key].isoformat()
    return {"ok": True, "enabled": control.enabled, "reason": control.reason, "latest": latest}
