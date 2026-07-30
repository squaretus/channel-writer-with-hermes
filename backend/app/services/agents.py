"""Canonical registry of physical Hermes agents visible to platform services and the admin UI."""
from __future__ import annotations

from dataclasses import dataclass

from app.config import HermesInstance


@dataclass(frozen=True, slots=True)
class AgentDefinition:
    key: HermesInstance
    label: str


AGENTS: tuple[AgentDefinition, ...] = (
    AgentDefinition("personal", "Личный Hermes"),
    AgentDefinition("editorial", "Редактор канала"),
)
AGENT_KEYS: tuple[HermesInstance, ...] = tuple(agent.key for agent in AGENTS)
_ORDER = {key: index for index, key in enumerate(AGENT_KEYS)}


def ordered_agent_keys(keys: list[str] | tuple[str, ...]) -> list[HermesInstance]:
    known = {key for key in keys if key in _ORDER}
    return sorted(known, key=_ORDER.__getitem__)  # type: ignore[return-value]


def agent_for_mcp_profile(profile: str) -> HermesInstance:
    """Профиль → агент, которому он принадлежит.

    Профиль — это ПАРА «агент × режим работы» (разговор, автономный проход, разбор почты), поэтому
    у одного агента их бывает несколько. Для владельца это один агент с переключателем режима."""
    if profile == "personal" or profile.startswith("personal-"):
        return "personal"
    if profile.startswith("editorial-"):
        return "editorial"
    raise ValueError(f"MCP profile does not belong to a Hermes agent: {profile}")
