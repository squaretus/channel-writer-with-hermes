"""Доступ к письмам построчно: получить письмо, собрать переписку, отдать пачку на индексацию.

Тот же раскол, что у новостей: здесь — доступ к строкам (как ``messages.py``), поиск — в
``mail_search.py`` (как ``news_search.py``).

Ни одна функция здесь не ходит в сеть: тела заполняет только `worker`. Это осознанно — так у
агентского контейнера нет причины держать пароли ящиков."""
from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.mail_message import MailMessage

INDEX_BODY_CHARS = 1000


def index_text(row: MailMessage) -> str:
    """Текст для вектора.

    У письма одна тема почти ничего не говорит (в отличие от заголовка новости), поэтому берём тему
    плюс начало тела."""
    body = (row.body_text or row.snippet or "")[:INDEX_BODY_CHARS]
    return f"{row.subject}\n{body}".strip()


def _needs_index_clause(key: str):
    """«Нужна (пере)индексация» = текущего ключа модели НЕТ в множестве ``indexed_by``.

    Ровно тот же приём, что в ``services/messages.py``: трекинг — это множество ключей моделей,
    а не статус."""
    return ~MailMessage.indexed_by.contains([key])


async def list_mail_to_index(session: AsyncSession, *, key: str, limit: int) -> list[MailMessage]:
    return list(
        (
            await session.execute(
                select(MailMessage)
                .where(_needs_index_clause(key))
                .order_by(MailMessage.date_sent.desc().nullslast())
                .limit(limit)
            )
        ).scalars()
    )


async def count_mail_to_index(session: AsyncSession, *, key: str) -> int:
    return int(
        (
            await session.execute(
                select(func.count()).select_from(MailMessage).where(_needs_index_clause(key))
            )
        ).scalar_one()
    )


async def mail_by_ids(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, MailMessage]:
    if not ids:
        return {}
    rows = (
        await session.execute(select(MailMessage).where(MailMessage.id.in_(ids)))
    ).scalars()
    return {row.id: row for row in rows}


async def search_by_text(
    session: AsyncSession, *, query: str, limit: int, account_id=None
) -> list[MailMessage]:
    """ilike-ветка гибрида: тема, отправитель, сниппет, тело."""
    pattern = f"%{query.strip()}%"
    stmt = select(MailMessage).where(
        or_(
            MailMessage.subject.ilike(pattern),
            MailMessage.from_addr.ilike(pattern),
            MailMessage.from_name.ilike(pattern),
            MailMessage.snippet.ilike(pattern),
            MailMessage.body_text.ilike(pattern),
        )
    )
    if account_id is not None:
        stmt = stmt.where(MailMessage.account_id == account_id)
    rows = (
        await session.execute(stmt.order_by(MailMessage.date_sent.desc().nullslast()).limit(limit))
    ).scalars()
    return list(rows)


async def get_message(session: AsyncSession, message_id: str) -> MailMessage | None:
    """Письмо по id. Только из БД — В СЕТЬ ЭТА ФУНКЦИЯ НЕ ХОДИТ.

    Раньше здесь была ленивая дотяжка тела по IMAP, и из-за неё агентскому контейнеру приходилось
    выдавать пароль ящика. Теперь тела заполняет только `worker` в фазе `sync_bodies`, а
    `mcp-personal-mail` вообще не имеет ключа расшифровки — креды ящиков физически отсутствуют
    в контуре, который разговаривает с агентом.

    Тела ещё нет → отдаём строку как есть; тул `mail_read` честно скажет, что тело догружается."""
    try:
        row_id = uuid.UUID(str(message_id))
    except (ValueError, AttributeError):
        return None

    return (
        await session.execute(select(MailMessage).where(MailMessage.id == row_id))
    ).scalar_one_or_none()


async def get_thread(session: AsyncSession, thread_key: str) -> list[MailMessage]:
    """Переписка целиком по ключу корня цепочки, от старых к свежим."""
    if not (thread_key or "").strip():
        return []
    return list(
        (
            await session.execute(
                select(MailMessage)
                .where(MailMessage.thread_key == thread_key)
                .order_by(MailMessage.date_sent.asc().nullsfirst())
            )
        ).scalars()
    )
