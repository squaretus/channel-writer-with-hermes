"""Управление независимыми general/editorial цепочками провайдеров."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.schemas.llm_route import (
    LlmRouteCertificationIn,
    LlmRouteMembershipIn,
    LlmRouteMembershipOut,
    LlmRouteName,
)
from app.services import llm_routes as svc

router = APIRouter(prefix="/admin/llm-routes", tags=["llm"])


def _out(membership) -> LlmRouteMembershipOut:
    return LlmRouteMembershipOut(
        id=membership.id,
        provider_id=membership.provider_id,
        route=membership.route,
        position=membership.position,
        certified_eval_revision=membership.certified_eval_revision,
        certified_at=membership.certified_at,
        created_at=membership.created_at,
        provider_label=membership.provider.label,
        provider_model=membership.provider.model,
    )


@router.get("", response_model=list[LlmRouteMembershipOut])
async def list_routes(session: AsyncSession = Depends(get_session)):
    return [_out(m) for m in await svc.list_memberships(session)]


@router.put("/{route}/{provider_id}", response_model=LlmRouteMembershipOut)
async def put_route(
    route: LlmRouteName,
    provider_id: uuid.UUID,
    body: LlmRouteMembershipIn,
    session: AsyncSession = Depends(get_session),
):
    try:
        return _out(
            await svc.upsert_membership(
                session, provider_id=provider_id, route=route, position=body.position
            )
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.delete("/{route}/{provider_id}", status_code=204)
async def delete_route(
    route: LlmRouteName, provider_id: uuid.UUID, session: AsyncSession = Depends(get_session)
):
    if not await svc.delete_membership(session, provider_id=provider_id, route=route):
        raise HTTPException(status_code=404, detail="membership не найден")


@router.post("/editorial/{provider_id}/certify", response_model=LlmRouteMembershipOut)
async def certify(
    provider_id: uuid.UUID,
    body: LlmRouteCertificationIn,
    session: AsyncSession = Depends(get_session),
):
    try:
        return _out(
            await svc.certify_editorial(
                session, provider_id=provider_id, eval_revision=body.eval_revision
            )
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/editorial/{provider_id}/revoke", response_model=LlmRouteMembershipOut)
async def revoke(provider_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    try:
        return _out(await svc.revoke_editorial(session, provider_id=provider_id))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

