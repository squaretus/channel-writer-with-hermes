from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool
from app.services import editorial_runs


@tool(category="Управление редактором")
async def list_editorial_runs(limit: int = 20) -> dict:
    """Покажи последние часовые slots редактора: publish, skip, block или crash."""
    limit = max(1, min(int(limit), 100))
    async with SessionLocal() as session:
        runs = await editorial_runs.recent_runs(session, limit=limit)
        rows = [await editorial_runs.run_output(session, run, detail=False) for run in runs]
    for row in rows:
        for key in ("id", "post_id"):
            if row.get(key):
                row[key] = str(row[key])
        for key in ("slot_started_at", "opened_at", "closed_at"):
            if row.get(key):
                row[key] = row[key].isoformat()
    return {"ok": True, "runs": rows}
