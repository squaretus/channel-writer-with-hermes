"""Read-only registry of Hermes agents assignable to providers."""
from __future__ import annotations

from fastapi import APIRouter

from app.schemas.agent import AgentDefinitionOut
from app.services.agents import AGENTS

router = APIRouter(prefix="/admin/agents", tags=["agents"])


@router.get("", response_model=list[AgentDefinitionOut])
async def list_agents():
    return AGENTS
