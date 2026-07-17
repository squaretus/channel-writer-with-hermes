"""Owner decision surface for exact one-shot workspace actions."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.schemas.workspace_approval import WorkspaceApprovalDecision, WorkspaceApprovalOut
from app.services.workspace_approvals import decide_approval, get_approval, list_approvals

router = APIRouter(prefix="/admin/workspace/approvals", tags=["workspace-approvals"])


@router.get("", response_model=list[WorkspaceApprovalOut])
async def approvals_list(
    limit: int = Query(100, ge=1, le=200),
    status: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    return await list_approvals(session, limit=limit, status=status)


@router.get("/{approval_id}", response_model=WorkspaceApprovalOut)
async def approval_detail(
    approval_id: uuid.UUID, session: AsyncSession = Depends(get_session)
):
    approval = await get_approval(session, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="workspace approval не найден")
    return approval


async def _decide(
    approval_id: uuid.UUID,
    body: WorkspaceApprovalDecision,
    session: AsyncSession,
    *,
    approved: bool,
) -> WorkspaceApprovalOut:
    approval = await get_approval(session, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="workspace approval не найден")
    try:
        approval = await decide_approval(
            session, approval, approved=approved, reason=body.reason
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return WorkspaceApprovalOut.model_validate(approval)


@router.post("/{approval_id}/approve", response_model=WorkspaceApprovalOut)
async def approval_approve(
    approval_id: uuid.UUID,
    body: WorkspaceApprovalDecision,
    session: AsyncSession = Depends(get_session),
):
    return await _decide(approval_id, body, session, approved=True)


@router.post("/{approval_id}/deny", response_model=WorkspaceApprovalOut)
async def approval_deny(
    approval_id: uuid.UUID,
    body: WorkspaceApprovalDecision,
    session: AsyncSession = Depends(get_session),
):
    return await _decide(approval_id, body, session, approved=False)
