from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool
from app.schemas.workspace_approval import WorkspaceApprovalOut
from app.services.workspace_approvals import decide_approval, get_approval


@tool(category="Workspace")
async def decide_workspace_approval(
    approval_id: str, approved: bool, owner_response: str = ""
) -> dict:
    """Зафиксируй решение владельца после ответа на `clarify`-кнопки в Telegram.

    Используй только сразу после `clarify` по конкретному approval_id:
    `Разрешить один раз` → approved=true, `Отклонить` → approved=false.
    Этот tool не выполняет workspace-действие; после approved=true вызови
    get_workspace_approval и повтори исходное действие с неизменёнными аргументами.
    """
    async with SessionLocal() as session:
        approval = await get_approval(session, approval_id)
        if approval is None:
            return {"ok": False, "error": "workspace approval не найден"}
        try:
            approval = await decide_approval(
                session,
                approval,
                approved=approved,
                reason=(owner_response or "").strip()[:1000],
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        **WorkspaceApprovalOut.model_validate(approval).model_dump(mode="json"),
        "next_action": "get_workspace_approval" if approved else "stop_without_action",
    }
