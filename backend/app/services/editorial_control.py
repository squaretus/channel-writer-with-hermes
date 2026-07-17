"""Хранилище общего редакционного kill switch."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionLocal
from app.models.editorial_agent_control import EditorialAgentControl


async def get_control(session: AsyncSession) -> EditorialAgentControl:
    control = (await session.execute(select(EditorialAgentControl).limit(1))).scalar_one_or_none()
    if control is None:
        control = EditorialAgentControl(enabled=True, reason="")
        session.add(control)
        await session.commit()
        await session.refresh(control)
    return control


async def set_enabled(
    session: AsyncSession, *, enabled: bool, reason: str = ""
) -> EditorialAgentControl:
    control = await get_control(session)
    control.enabled = enabled
    control.reason = (reason or "").strip()[:1000]
    await session.commit()
    await session.refresh(control)
    return control


async def editorial_enabled() -> tuple[bool, str]:
    async with SessionLocal() as session:
        control = await get_control(session)
        return control.enabled, control.reason

