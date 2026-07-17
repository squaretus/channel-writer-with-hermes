from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.mcp.registry import tool
from app.schemas.workspace_approval import WorkspaceApprovalOut
from app.services.workspace_approvals import get_approval, issue_token


@tool(category="Workspace")
async def get_workspace_approval(approval_id: str) -> dict:
    """Проверь решение владельца; one-shot token возвращается только после approve в чате или админке."""
    async with SessionLocal() as session:
        approval = await get_approval(session, approval_id)
        if approval is None:
            return {"ok": False, "error": "workspace approval не найден"}
        data = WorkspaceApprovalOut.model_validate(approval).model_dump(mode="json")
        if approval.status != "approved":
            return {"ok": True, **data, "approval_token": None}
        try:
            token = issue_token(approval, secret=settings.sandbox_approval_secret)
        except ValueError as exc:
            return {"ok": False, **data, "error": str(exc)}
    return {"ok": True, **data, "approval_token": token, "next_action": "retry_exact_action_once"}
