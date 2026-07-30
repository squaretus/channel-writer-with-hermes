"""Админ-роутер консоли агента: реестр агентов с их режимами и гранты инструментов.

Экран агента — единственное место, где владелец выключает инструменты. Доступное берётся из живого
реестра FastMCP (union-профиль ``admin-read``), пересечённого с потолком конкретного режима, поэтому
витрина не может разойтись с тем, что реально видит агент."""
from __future__ import annotations

import inspect

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.mcp import load_profile, mcp
from app.schemas.agent import AgentDefinitionOut, AgentToolOut, AgentToolUpdate
from app.services import tool_grants
from app.services.agents import AGENTS

from ...database import get_session
from ...models.mcp_tool_usage import McpToolUsage

router = APIRouter(prefix="/admin/agents", tags=["agents"])

load_profile()

_CATEGORY_ORDER = ["Сбор/лента", "Публикация", "Почта", "Прочее"]


def _agent_or_404(key: str):
    for agent in AGENTS:
        if agent.key == key:
            return agent
    raise HTTPException(status_code=404, detail="агент не найден")


def _mode_or_422(agent_key: str, mode: str) -> str:
    allowed = {profile for profile, _ in tool_grants.modes_for_agent(agent_key)}
    if mode not in allowed:
        raise HTTPException(
            status_code=422, detail=f"режим {mode} не принадлежит агенту {agent_key}"
        )
    return mode


@router.get("", response_model=list[AgentDefinitionOut])
async def list_agents():
    return [
        AgentDefinitionOut(
            key=agent.key,
            label=agent.label,
            modes=[
                {"profile": profile, "label": label}
                for profile, label in tool_grants.modes_for_agent(agent.key)
            ],
        )
        for agent in AGENTS
    ]


async def _tools_of(session: AsyncSession, key: str, mode: str) -> list[AgentToolOut]:
    profile = _mode_or_422(key, mode)
    ceiling = set(tool_grants.ceiling(profile))
    disabled = await tool_grants.disabled_tools(session, profile)
    used = {u.name: u.last_used_at for u in (await session.execute(select(McpToolUsage))).scalars()}
    order = {c: i for i, c in enumerate(_CATEGORY_ORDER)}

    out = [
        AgentToolOut(
            name=t.name,
            category=(t.meta or {}).get("category", "Прочее"),
            description=inspect.cleandoc(t.description) if t.description else "",
            last_used_at=used.get(t.name),
            enabled=t.name not in disabled,
            reason=disabled.get(t.name, ""),
        )
        for t in mcp._tool_manager.list_tools()
        if t.name in ceiling
    ]
    out.sort(key=lambda x: (order.get(x.category, len(order)), x.name))
    return out


@router.get("/{key}/tools", response_model=list[AgentToolOut])
async def agent_tools(
    key: str,
    mode: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    _agent_or_404(key)
    return await _tools_of(session, key, mode)


@router.put("/{key}/tools/{tool}", response_model=AgentToolOut)
async def set_agent_tool(
    key: str,
    tool: str,
    body: AgentToolUpdate,
    mode: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    _agent_or_404(key)
    profile = _mode_or_422(key, mode)
    try:
        await tool_grants.set_grant(
            session, profile=profile, tool=tool, enabled=body.enabled, reason=body.reason
        )
    except tool_grants.GrantError as e:
        raise HTTPException(status_code=422, detail=str(e))

    for row in await _tools_of(session, key, mode):
        if row.name == tool:
            return row
    raise HTTPException(status_code=404, detail="инструмент не найден в этом режиме")
