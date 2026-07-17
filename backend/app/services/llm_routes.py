"""Выбор провайдеров по явным general/editorial routes."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Iterable, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.llm_provider import LlmProvider
from app.models.llm_provider_route import LlmProviderRoute
from app.services.llm_providers import _has_key, provider_available


RouteName = Literal["general", "editorial"]


class UnknownModelRoute(ValueError):
    pass


def resolve_model_route(model: object) -> RouteName:
    value = str(model or "").strip().lower()
    aliases: dict[str, RouteName] = {
        "custom/general": "general",
        "general": "general",
        "custom/editorial": "editorial",
        "editorial": "editorial",
    }
    try:
        return aliases[value]
    except KeyError as exc:
        raise UnknownModelRoute(f"неизвестный LLM route: {value or '<empty>'}") from exc


def routed_candidates(
    memberships: Iterable[LlmProviderRoute], route: RouteName, now: datetime | None = None
) -> list[LlmProvider]:
    now = now or datetime.now(timezone.utc)
    eligible: list[LlmProviderRoute] = []
    for membership in memberships:
        provider = membership.provider
        if membership.route != route:
            continue
        if route == "editorial" and not (
            membership.certified_eval_revision and membership.certified_at is not None
        ):
            continue
        if not (
            (provider.category or "chat") == "chat"
            and provider.enabled
            and _has_key(provider)
            and provider.base_url
            and provider.model
        ):
            continue
        eligible.append(membership)
    eligible.sort(key=lambda membership: membership.position)
    available = [m.provider for m in eligible if provider_available(m.provider, now)]
    unavailable = [m.provider for m in eligible if not provider_available(m.provider, now)]
    return available + unavailable


async def route_candidates(session: AsyncSession, route: RouteName) -> list[LlmProvider]:
    rows = await session.execute(
        select(LlmProviderRoute)
        .where(LlmProviderRoute.route == route)
        .options(joinedload(LlmProviderRoute.provider))
        .order_by(LlmProviderRoute.position, LlmProviderRoute.created_at)
    )
    return routed_candidates(rows.scalars(), route)


async def list_memberships(session: AsyncSession) -> list[LlmProviderRoute]:
    rows = await session.execute(
        select(LlmProviderRoute)
        .options(joinedload(LlmProviderRoute.provider))
        .order_by(LlmProviderRoute.route, LlmProviderRoute.position)
    )
    return list(rows.scalars())


async def upsert_membership(
    session: AsyncSession, *, provider_id: uuid.UUID, route: RouteName, position: int | None
) -> LlmProviderRoute:
    provider = await session.get(LlmProvider, provider_id)
    if provider is None:
        raise LookupError("провайдер не найден")
    if (provider.category or "chat") != "chat":
        raise ValueError("в agent route можно добавить только chat-провайдер")
    membership = (
        await session.execute(
            select(LlmProviderRoute).where(
                LlmProviderRoute.provider_id == provider_id, LlmProviderRoute.route == route
            )
        )
    ).scalar_one_or_none()
    if position is None:
        max_position = (
            await session.execute(
                select(func.max(LlmProviderRoute.position)).where(LlmProviderRoute.route == route)
            )
        ).scalar_one_or_none()
        position = 0 if max_position is None else max_position + 1
    if membership is None:
        membership = LlmProviderRoute(provider_id=provider_id, route=route, position=position)
        session.add(membership)
    else:
        membership.position = position
    await session.commit()
    return (
        await session.execute(
            select(LlmProviderRoute)
            .where(LlmProviderRoute.id == membership.id)
            .options(joinedload(LlmProviderRoute.provider))
        )
    ).scalar_one()


async def delete_membership(
    session: AsyncSession, *, provider_id: uuid.UUID, route: RouteName
) -> bool:
    membership = (
        await session.execute(
            select(LlmProviderRoute).where(
                LlmProviderRoute.provider_id == provider_id, LlmProviderRoute.route == route
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        return False
    await session.delete(membership)
    await session.commit()
    return True


async def certify_editorial(
    session: AsyncSession, *, provider_id: uuid.UUID, eval_revision: str
) -> LlmProviderRoute:
    membership = (
        await session.execute(
            select(LlmProviderRoute).where(
                LlmProviderRoute.provider_id == provider_id,
                LlmProviderRoute.route == "editorial",
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise LookupError("сначала добавьте провайдера в editorial route")
    membership.certified_eval_revision = eval_revision.strip()
    membership.certified_at = datetime.now(timezone.utc)
    await session.commit()
    return (
        await session.execute(
            select(LlmProviderRoute)
            .where(LlmProviderRoute.id == membership.id)
            .options(joinedload(LlmProviderRoute.provider))
        )
    ).scalar_one()


async def revoke_editorial(session: AsyncSession, *, provider_id: uuid.UUID) -> LlmProviderRoute:
    membership = (
        await session.execute(
            select(LlmProviderRoute).where(
                LlmProviderRoute.provider_id == provider_id,
                LlmProviderRoute.route == "editorial",
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise LookupError("провайдер не состоит в editorial route")
    membership.certified_eval_revision = ""
    membership.certified_at = None
    await session.commit()
    return (
        await session.execute(
            select(LlmProviderRoute)
            .where(LlmProviderRoute.id == membership.id)
            .options(joinedload(LlmProviderRoute.provider))
        )
    ).scalar_one()

