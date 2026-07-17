from __future__ import annotations

from typing import Any

from app.database import SessionLocal
from app.mcp.registry import tool
from app.schemas.workspace_approval import WorkspaceApprovalOut
from app.services.workspace_approvals import approval_clarify_payload, request_approval


@tool(category="Workspace")
async def request_workspace_approval(
    operation: str, payload: dict[str, Any], summary: str = ""
) -> dict:
    """Попроси владельца подтвердить одно точное опасное workspace-действие.

    Передай operation и approval_payload, которые вернул workspace tool. Этот вызов только создаёт
    pending request и сам не подтверждает действие. Сразу после ответа вызови `clarify`
    с `clarify.question` и `clarify.choices`, затем передай выбор владельца в
    decide_workspace_approval. После approved=true используй get_workspace_approval.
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
        "clarify": approval_clarify_payload(approval),
        "next_action": "ask_owner_via_clarify_buttons",
    }
