"""Сервис персоны агента (SOUL.md): чтение/запись файла на общем томе + версии в Postgres.

Активный SOUL — ФАЙЛ (hermes грузит его в системный промпт, Layer 1). При каждой записи (владельцем
из веба или агентом тулом edit_soul) снимок пишется в soul_versions — для истории и отката.

Запись файла — атомарная (temp + os.replace): backend и агент пишут в один файл, читатель (в т.ч.
hermes при сборке промпта) не должен поймать частичную запись. Порядок: файл (источник истины
«текущего») → версия в БД. Путь пуст / файла нет → мягкий unavailable (как hermes_chat/hermes_cron),
не 500.
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7

from ..models.soul_version import SoulVersion

MAX_SOUL_CHARS = 20000  # лимит Hermes: длиннее — обрезается при сборке системного промпта

# Грубый гард против инъекций в персону (попытка перехватить системную роль). Не «блок-лист на всё» —
# best-effort, как инъекц-скан самого Hermes; при срабатывании запись отклоняется (SoulError → 422).
_INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous",
    "disregard the above",
    "system prompt:",
)


class SoulError(ValueError):
    """Ошибка валидации SOUL (пусто / над лимитом / инъекция / путь не настроен) → роут отдаёт 422."""


def _read_file(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (FileNotFoundError, IsADirectoryError, OSError):
        return None


def _write_file_atomic(path: str, content: str) -> None:
    """Атомарная запись: temp в том же каталоге + os.replace (rename атомарен в пределах ФС)."""
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".soul.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _validate(content: str) -> str:
    text = (content or "").strip()
    if not text:
        raise SoulError("SOUL не может быть пустым")
    if len(text) > MAX_SOUL_CHARS:
        raise SoulError(f"SOUL слишком длинный: {len(text)} символов (лимит {MAX_SOUL_CHARS})")
    low = text.lower()
    if any(m in low for m in _INJECTION_MARKERS):
        raise SoulError("текст похож на инъекцию промпта — правка отклонена")
    return text


async def read_soul(path: str) -> dict:
    """Текущий SOUL с диска. Путь пуст / нет файла → {'unavailable': True}."""
    if not path:
        return {"content": "", "char_count": 0, "cap": MAX_SOUL_CHARS, "unavailable": True}
    content = await asyncio.to_thread(_read_file, path)
    if content is None:
        return {"content": "", "char_count": 0, "cap": MAX_SOUL_CHARS, "unavailable": True}
    return {
        "content": content,
        "char_count": len(content),
        "cap": MAX_SOUL_CHARS,
        "unavailable": False,
    }


async def write_soul(
    session: AsyncSession, path: str, content: str, author: str, note: str | None = None
) -> SoulVersion:
    """Записать новый SOUL: валидация → атомарная запись файла (источник истины «текущего») → снимок
    версии в БД. SoulError на пустоту/лимит/инъекцию/ненастроенный путь."""
    if not path:
        raise SoulError("путь к SOUL не настроен (HERMES_SOUL_PATH)")
    text = _validate(content)
    await asyncio.to_thread(_write_file_atomic, path, text)
    version = SoulVersion(id=uuid7(), content=text, author=author, note=note, char_count=len(text))
    session.add(version)
    await session.commit()
    await session.refresh(version)
    return version


async def list_versions(session: AsyncSession, limit: int = 50) -> list[SoulVersion]:
    """Версии SOUL, свежие первыми (UUIDv7 монотонен) — для истории на экране «Персона»."""
    q = select(SoulVersion).order_by(SoulVersion.id.desc()).limit(limit)
    return list((await session.execute(q)).scalars().all())


async def get_version(session: AsyncSession, version_id: uuid.UUID) -> SoulVersion | None:
    return await session.get(SoulVersion, version_id)


async def revert(
    session: AsyncSession, path: str, version_id: uuid.UUID, author: str = "owner"
) -> SoulVersion | None:
    """Откат к версии: пишет её content как НОВУЮ версию (линейная история). None — версии нет."""
    src = await session.get(SoulVersion, version_id)
    if src is None:
        return None
    return await write_soul(session, path, src.content, author, note=f"откат к {str(version_id)[:8]}")
