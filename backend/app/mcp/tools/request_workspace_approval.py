from __future__ import annotations

from typing import Any

from app.database import SessionLocal
from app.mcp.registry import tool
from app.schemas.workspace_approval import WorkspaceApprovalOut
from app.services.workspace_approvals import request_approval


@tool(category="Workspace")
async def request_workspace_approval(
    operation: str, payload: dict[str, Any], summary: str = ""
) -> dict:
    """Попроси владельца подтвердить одно точное опасное workspace-действие.

    Передай operation и approval_payload, которые вернул workspace tool. Этот вызов только создаёт
    pending request и сам не подтверждает действие. После решения владельца используй
    get_workspace_approval.
    """
    async with SessionLocal() as session:
        try:
            approval = await request_approval(
                session, operation=operation, payload=payload, summary=summary
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        **WorkspaceApprovalOut.model_validate(approval).model_dump(mode="json"),
        "next_action": "wait_for_owner_decision",
    }
