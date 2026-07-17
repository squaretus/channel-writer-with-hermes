"""Provider selection filtered by the physical Hermes agent and provider category."""
from __future__ import annotations

import secrets

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import HermesInstance, settings
from app.models.llm_provider import LlmProvider
from app.models.llm_provider_agent import LlmProviderAgent
from app.services.agents import AGENT_KEYS
from app.services.llm_providers import ordered_candidates, primary_provider


class UnknownAgentAlias(ValueError):
    pass


class AgentAuthenticationError(ValueError):
    def __init__(self, message: str, status_code: int = 401) -> None:
        super().__init__(message)
        self.status_code = status_code


def resolve_agent_alias(model: object) -> HermesInstance:
    value = str(model or "").strip().lower()
    aliases: dict[str, HermesInstance] = {
        "custom/general": "personal",
        "general": "personal",
        "custom/personal": "personal",
        "personal": "personal",
        "custom/editorial": "editorial",
        "editorial": "editorial",
    }
    try:
        return aliases[value]
    except KeyError as exc:
        raise UnknownAgentAlias(f"неизвестный агент в model alias: {value or '<empty>'}") from exc


def authenticate_agent_alias(model: object, authorization: str) -> HermesInstance:
    """Bind the request to a physical agent token and require the model alias to agree."""
    alias_agent = resolve_agent_alias(model)
    scheme, separator, token = authorization.strip().partition(" ")
    if separator != " " or scheme.lower() != "bearer" or not token:
        raise AgentAuthenticationError("необходим Bearer token физического агента")

    configured: tuple[tuple[HermesInstance, str], ...] = (
        ("personal", settings.personal_mcp_token),
        ("editorial", settings.editorial_interactive_mcp_token),
    )
    if any(len(value) < 20 for _, value in configured):
        raise AgentAuthenticationError(
            "proxy identity tokens не настроены", status_code=503
        )
    matches = [
        agent_key
        for agent_key, expected in configured
        if secrets.compare_digest(token, expected)
    ]
    if len(matches) != 1:
        status = 503 if len(matches) > 1 else 401
        message = (
            "proxy identity tokens должны быть уникальны"
            if len(matches) > 1
            else "неверный token физического агента"
        )
        raise AgentAuthenticationError(message, status_code=status)
    if matches[0] != alias_agent:
        raise AgentAuthenticationError(
            "model alias не соответствует физическому агенту", status_code=403
        )
    return alias_agent


async def providers_for_agent(
    session: AsyncSession, *, agent_key: HermesInstance, category: str
) -> list[LlmProvider]:
    rows = await session.execute(
        select(LlmProvider)
        .join(LlmProviderAgent, LlmProviderAgent.provider_id == LlmProvider.id)
        .where(
            LlmProviderAgent.agent_key == agent_key,
            func.coalesce(LlmProvider.category, "chat") == category,
        )
        .options(selectinload(LlmProvider.agent_access))
        .order_by(LlmProvider.position, LlmProvider.created_at)
    )
    return list(rows.scalars().unique())


async def agent_candidates(
    session: AsyncSession, *, agent_key: HermesInstance, category: str
) -> list[LlmProvider]:
    providers = await providers_for_agent(session, agent_key=agent_key, category=category)
    return ordered_candidates(providers, category=category)


async def agent_primary_provider(
    session: AsyncSession, *, agent_key: HermesInstance, category: str
) -> LlmProvider | None:
    providers = await providers_for_agent(session, agent_key=agent_key, category=category)
    return primary_provider(providers, category=category)


async def unique_agent_primary_providers(
    session: AsyncSession, *, category: str
) -> list[LlmProvider]:
    rows = await session.execute(
        select(LlmProvider, LlmProviderAgent.agent_key)
        .join(LlmProviderAgent, LlmProviderAgent.provider_id == LlmProvider.id)
        .where(
            LlmProviderAgent.agent_key.in_(AGENT_KEYS),
            func.coalesce(LlmProvider.category, "chat") == category,
        )
        .options(selectinload(LlmProvider.agent_access))
        .order_by(LlmProvider.position, LlmProvider.created_at)
    )
    by_agent: dict[str, list[LlmProvider]] = {key: [] for key in AGENT_KEYS}
    for provider, agent_key in rows.unique():
        by_agent[agent_key].append(provider)

    unique: dict[object, LlmProvider] = {}
    for agent_key in AGENT_KEYS:
        provider = primary_provider(by_agent[agent_key], category=category)
        if provider is not None:
            unique.setdefault(provider.id, provider)
    return list(unique.values())
