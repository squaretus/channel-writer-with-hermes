"""Гранты MCP-тулов: чтение и запись выключателей владельца.

Три слоя прав, роли разделены жёстко:

* ``hermes/capabilities/*.yaml`` — что агент ПРОСИТ у сервера (клиентский include);
* ``app/mcp/profiles.py`` — ПОТОЛОК: что режиму в принципе доступно;
* эта таблица — владельческий выключатель поверх потолка.

Ключевой инвариант: гранты умеют ТОЛЬКО сужать. Тул, которого нет в потолке режима, включить нельзя —
``set_grant`` бросает ``GrantError``. Иначе экран админки сам стал бы средством повышения привилегий,
и серверный allowlist перестал бы быть границей.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7

from app.mcp.profiles import tool_modules
from app.models.agent_tool_grant import AgentToolGrant
from app.services.agents import agent_for_mcp_profile


class GrantError(ValueError):
    """Грант нарушает потолок или ссылается на несуществующий режим."""


# Внутреннее имя профиля → как режим называется для владельца. Слова «профиль» в UI нет.
MODE_LABELS: dict[str, str] = {
    "personal": "Разговор",
    "personal-mail": "Разбор почты",
    "editorial-interactive": "Разговор",
    "editorial-cron": "Автономный проход",
}


def modes_for_agent(agent: str) -> list[tuple[str, str]]:
    """Режимы агента в порядке объявления ``MODE_LABELS``.

    Отдаём только те режимы, под которыми РЕАЛЬНО есть профиль в ``profiles.py``: словарь меток
    ведётся руками и может забежать вперёд кода. Профиль ``admin-read`` — витрина каталога, а не
    режим, и в словаре его нет вовсе."""
    out: list[tuple[str, str]] = []
    for profile, label in MODE_LABELS.items():
        try:
            if agent_for_mcp_profile(profile) != agent:
                continue
            tool_modules(profile)
        except ValueError:
            continue
        out.append((profile, label))
    return out


def ceiling(profile: str) -> tuple[str, ...]:
    """Потолок режима — то, что разрешает КОД. Единственный источник правды о максимуме."""
    return tool_modules(profile)


async def disabled_tools(session: AsyncSession, profile: str) -> dict[str, str]:
    """``{tool: reason}`` только для выключенных. Пустой dict = всё, что в потолке, включено."""
    rows = (
        await session.execute(
            select(AgentToolGrant).where(
                AgentToolGrant.profile == profile, AgentToolGrant.enabled.is_(False)
            )
        )
    ).scalars()
    return {row.tool: row.reason for row in rows}


async def set_grant(
    session: AsyncSession, *, profile: str, tool: str, enabled: bool, reason: str = ""
) -> None:
    if profile not in MODE_LABELS:
        raise GrantError(f"неизвестный режим: {profile}")
    if tool not in ceiling(profile):
        raise GrantError(
            f"инструмент {tool} не входит в потолок режима {profile} — "
            "включить его можно только правкой profiles.py с ревью"
        )
    now = datetime.now(timezone.utc)
    stmt = (
        insert(AgentToolGrant)
        .values(
            id=uuid7(),
            profile=profile,
            tool=tool,
            enabled=enabled,
            reason=reason,
            updated_at=now,
        )
        .on_conflict_do_update(
            constraint="uq_agent_tool_grants_profile_tool",
            set_={"enabled": enabled, "reason": reason, "updated_at": now},
        )
    )
    await session.execute(stmt)
    await session.commit()
