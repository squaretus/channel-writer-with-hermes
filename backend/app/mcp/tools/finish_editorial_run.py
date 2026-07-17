from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool
from app.services import editorial_runs


@tool(category="Публикация")
async def finish_editorial_run(run_id: str, outcome: str, rationale: str) -> dict:
    """Заверши часовой slot БЕЗ поста осознанным решением.

    outcome: no_worthy_story | insufficient_evidence | duplicate_event | editorial_skip.
    rationale свободно объясняет редакционный выбор. Terminal slot нельзя открыть заново.
    """
    if len((rationale or "").strip()) < 10:
        return {"ok": False, "error": "нужен содержательный rationale"}
    async with SessionLocal() as session:
        run = await editorial_runs.get_open_run(session, run_id)
        if run is None:
            return {"ok": False, "error": "slot не найден или уже завершён"}
        try:
            run = await editorial_runs.finish_run(
                session, run, outcome=outcome, rationale=rationale
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
    return {"ok": True, "run_id": str(run.id), "status": run.status, "outcome": run.outcome}
