"""Операции с сообщениями: список (+period), стрим-курсор, сохранение с дедупом."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from sqlalchemy import and_, func, not_, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7

from ..config import settings
from ..models.message import Message
from ..models.post_source import PostSource
from .period import resolve_period

# Допустимые статусы сообщения: pending (ожидает) → posted (использовано в публикации) | rejected
# (отклонено); archived — ушло из свежей ленты в архив для ретро-постов.
VALID_STATUSES = ("pending", "posted", "rejected", "archived")

# Разрешённые РУЧНЫЕ переходы (админка/MCP set_status). В posted вручную нельзя — его ставит
# система при использовании новости в публикации (publish/approve_draft → set_message_status).
# Источник истины и для фронтового меню StatusSelect.
MANUAL_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"rejected", "archived"},
    "rejected": {"pending", "archived"},
    "archived": {"pending", "rejected"},
    "posted": {"pending"},
}


async def list_pending(session: AsyncSession, limit: int = 20) -> list[Message]:
    """Неразобранные СВЕЖИЕ сообщения (status=pending), свежие первыми. Архив (archived) сюда не попадает."""
    q = (
        select(Message)
        .where(Message.status == "pending")
        .order_by(Message.received_at.desc())
        .limit(limit)
    )
    return list((await session.execute(q)).scalars().all())


async def count_pending(session: AsyncSession) -> int:
    """Сколько всего неразобранных в ленте — сигнал агенту, что за окном get_pending есть ещё."""
    q = select(func.count()).select_from(Message).where(Message.status == "pending")
    return int((await session.execute(q)).scalar_one())


async def archive_stale(session: AsyncSession, max_age_days: int) -> int:
    """Флип pending → archived для новостей старше max_age_days (по received_at). Старьё уходит из свежей
    ленты, но сохраняется для ретро-постов. Возвращает число заархивированных."""
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    stmt = (
        update(Message)
        .where(Message.status == "pending", Message.received_at < cutoff)
        .values(status="archived")
    )
    res = await session.execute(stmt)
    await session.commit()
    return res.rowcount or 0


async def list_archive_unused(session: AsyncSession, limit: int = 10) -> list[Message]:
    """Архивные новости, по которым ещё НЕТ поста (чтобы ретро не повторялось) — случайной выборкой."""
    used = select(PostSource.message_id)
    q = (
        select(Message)
        .where(Message.status == "archived", Message.id.not_in(used))
        .order_by(func.random())
        .limit(limit)
    )
    return list((await session.execute(q)).scalars().all())


async def list_posted(session: AsyncSession, limit: int = 10) -> list[Message]:
    """Новости, использованные в публикациях (status=posted), свежие первыми — для MCP get_posted."""
    q = (
        select(Message)
        .where(Message.status == "posted")
        .order_by(Message.received_at.desc())
        .limit(limit)
    )
    return list((await session.execute(q)).scalars().all())


async def set_message_status(session: AsyncSession, message_id: uuid.UUID, status: str) -> bool:
    """СИСТЕМНЫЙ сеттер статуса (publish/approve_draft): без проверки переходов.
    ValueError на недопустимый статус; False — если не найдено."""
    if status not in VALID_STATUSES:
        raise ValueError(f"недопустимый статус: {status!r} (ожидался один из {VALID_STATUSES})")
    msg = await session.get(Message, message_id)
    if msg is None:
        return False
    msg.status = status
    await session.commit()
    return True


async def apply_manual_status(
    session: AsyncSession, message_id: uuid.UUID, status: str
) -> Message | None:
    """РУЧНАЯ смена статуса (админка/MCP set_status) с проверкой перехода по MANUAL_TRANSITIONS.

    Same-status — идемпотентный no-op. ValueError — недопустимый статус или запрещённый переход;
    None — сообщение не найдено.
    """
    if status not in VALID_STATUSES:
        raise ValueError(f"недопустимый статус: {status!r} (ожидался один из {VALID_STATUSES})")
    msg = await session.get(Message, message_id)
    if msg is None:
        return None
    if msg.status == status:
        return msg
    if status not in MANUAL_TRANSITIONS.get(msg.status, set()):
        allowed = ", ".join(sorted(MANUAL_TRANSITIONS.get(msg.status, set()))) or "—"
        raise ValueError(
            f"переход {msg.status} → {status} запрещён (из {msg.status} можно: {allowed}; "
            "posted ставит только система при публикации)"
        )
    msg.status = status
    await session.commit()
    return msg


async def list_messages(
    session: AsyncSession,
    *,
    period: str | None = None,
    account_id: uuid.UUID | None = None,
    status: str | list[str] | None = None,
    channels: list[str] | None = None,
    limit: int = 200,
) -> list[Message]:
    """Фильтры — СЕРВЕРНЫЕ (не поверх клиентского окна): status — один или список,
    channels — список channel_key. Мусорный статус → ValueError (роут отдаст 422)."""
    statuses = [status] if isinstance(status, str) else list(status or [])
    bad = [s for s in statuses if s not in VALID_STATUSES]
    if bad:
        raise ValueError(f"недопустимый статус: {bad[0]!r} (ожидался один из {VALID_STATUSES})")
    start, end = resolve_period(period)
    q = select(Message).order_by(Message.received_at.desc()).limit(limit)
    if start is not None:
        q = q.where(Message.received_at >= start)
    if end is not None:
        q = q.where(Message.received_at <= end)
    if account_id is not None:
        q = q.where(Message.account_id == account_id)
    if statuses:
        q = q.where(Message.status.in_(statuses))
    if channels:
        q = q.where(Message.channel_key.in_(channels))
    return list((await session.execute(q)).scalars().all())


async def list_channels(session: AsyncSession) -> list[dict]:
    """Опции фильтра «Источники» для ленты: уникальные channel_key + свежий title (по последнему
    сообщению канала). Из ВСЕЙ таблицы, а не из загруженного окна выборки."""
    q = (
        select(Message.channel_key, Message.channel_title)
        .distinct(Message.channel_key)
        .order_by(Message.channel_key, Message.id.desc())
    )
    rows = (await session.execute(q)).all()
    return [{"key": key, "title": title or key} for key, title in rows]


async def messages_since(session: AsyncSession, cursor_id: uuid.UUID | None, limit: int = 200) -> list[Message]:
    """Сообщения новее курсора (UUIDv7 монотонен по времени → сортировка по id)."""
    q = select(Message).order_by(Message.id.asc()).limit(limit)
    if cursor_id is not None:
        q = q.where(Message.id > cursor_id)
    return list((await session.execute(q)).scalars().all())


async def latest_id(session: AsyncSession) -> uuid.UUID | None:
    return (
        await session.execute(select(Message.id).order_by(Message.id.desc()).limit(1))
    ).scalar_one_or_none()


async def delete_message(session: AsyncSession, message_id: uuid.UUID) -> bool:
    """Удаляет сообщение + его скачанные медиа (best-effort). False, если не найдено.

    ValueError — новость привязана к посту (post_sources): иначе FK CASCADE молча отвязал бы
    источник от поста. Сначала удаляется пост (его источники вернутся в pending)."""
    msg = await session.get(Message, message_id)
    if msg is None:
        return False
    linked = (
        await session.execute(
            select(PostSource.id).where(PostSource.message_id == message_id).limit(1)
        )
    ).first()
    if linked is not None:
        raise ValueError(
            "новость — источник поста; сначала удалите пост (источники вернутся в «Ожидает»)"
        )
    for m in msg.media or []:
        src = m.get("src") if isinstance(m, dict) else None
        if src and "/api/v1/media/" in src:
            name = src.split("/api/v1/media/", 1)[1].split("/", 1)[0]
            if name:
                shutil.rmtree(Path(settings.media_dir) / name, ignore_errors=True)
    await session.delete(msg)
    await session.commit()
    return True


async def search_by_text(
    session: AsyncSession, *, query: str, statuses: list[str], limit: int = 20
) -> list[Message]:
    """ilike-поиск новостей по заголовку/тексту с фильтром статуса (фолбэк и часть гибрида RAG-поиска).
    Пустой query → []."""
    q = (query or "").strip()
    if not q:
        return []
    like = f"%{q}%"
    stmt = (
        select(Message)
        .where(
            Message.status.in_(statuses),
            or_(Message.title.ilike(like), Message.text.ilike(like)),
        )
        .order_by(Message.received_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_messages_by_ids(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, Message]:
    """Добрать новости по id (для вектор-ветки поиска). Возвращает {id: Message} — актуальные из БД."""
    if not ids:
        return {}
    rows = (await session.execute(select(Message).where(Message.id.in_(ids)))).scalars()
    return {m.id: m for m in rows}


# Новость нуждается в индексации заголовка, если под ТЕКУЩИЙ ключ коллекции (provider:model) ещё нет
# индекса (key ∉ indexed_by). Смена модели → другой ключ → переиндекс; смена туда-обратно не дублирует
# (ключ уже в наборе). key=None (нет провайдера) → считаем ещё-не-индексированные (пустой набор).
def _needs_index_clause(key: str | None):
    if key is None:
        cond = func.coalesce(func.jsonb_array_length(Message.indexed_by), 0) == 0
    else:
        cond = not_(Message.indexed_by.contains([key]))
    return and_(Message.status.in_(("pending", "posted")), cond)


async def list_to_index(session: AsyncSession, key: str | None = None, limit: int = 50) -> list[Message]:
    """Батч новостей для индексатора под текущий ключ коллекции (свежие первыми)."""
    q = select(Message).where(_needs_index_clause(key)).order_by(Message.received_at.desc()).limit(limit)
    return list((await session.execute(q)).scalars().all())


async def count_to_index(session: AsyncSession, key: str | None = None) -> int:
    """Бэклог индексации новостей под текущий ключ (для вкладки «Индексация»)."""
    q = select(func.count()).select_from(Message).where(_needs_index_clause(key))
    return int((await session.execute(q)).scalar_one())


async def save_message(
    session: AsyncSession, account_id: uuid.UUID, fields: dict, *, commit: bool = True
) -> uuid.UUID | None:
    """INSERT c ON CONFLICT(hash) DO NOTHING. Возвращает id новой строки или None (дубль).

    Core-insert не применяет ORM-дефолт id (uuid7) — задаём явно.
    commit=False → вставку не коммитим (батч-приём: один commit на всю ленту у вызывающего);
    дедуп по UNIQUE(hash) действует и внутри одной транзакции.
    """
    stmt = (
        insert(Message)
        .values(id=uuid7(), account_id=account_id, **fields)
        .on_conflict_do_nothing(index_elements=["hash"])
        .returning(Message.id)
    )
    res = await session.execute(stmt)
    if commit:
        await session.commit()
    row = res.first()
    return row[0] if row else None
