"""Потоки писем и устойчивые решения по ним.

Реестр потоков — центр всей фичи. Без него недельный проход агента бесполезен: он предлагал бы
отписаться от одних и тех же рассылок каждую неделю. Агрегат пересчитывается целиком одним SQL
после синка, а не по письму — так дешевле и не расходится с данными.
"""
from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7

from app.models.mail_decision import MailDecision
from app.models.mail_stream import MailStream

_NEWSLETTER_HINTS = ("noreply", "no-reply", "newsletter", "mailer", "notification", "digest")
_SERVICE_HINTS = ("support", "billing", "invoice", "receipt", "security", "account", "payment")

DECISIONS = ("keep_forever", "queued", "unsubscribed", "ignored")
FINAL_DECISIONS = ("keep_forever", "unsubscribed")


class DecisionError(ValueError):
    """Решение неизвестно или противоречит уже принятому окончательному."""


def classify_kind(*, list_id: str, from_addr: str, msg_count: int, unread_count: int) -> str:
    """ЧИСТАЯ: тип потока по формальным признакам, без модели.

    Это грубая подсказка для сортировки на экране, а не приговор: настоящую оценку «нужное или
    мусор» делает агент, читая письма."""
    addr = (from_addr or "").lower()
    if list_id:
        return "newsletter"
    if any(hint in addr for hint in _NEWSLETTER_HINTS):
        return "newsletter" if msg_count > 3 else "service"
    if any(hint in addr for hint in _SERVICE_HINTS):
        return "service"
    if msg_count <= 2 and unread_count == 0:
        return "system"
    return "person"


_AGGREGATE_SQL = text(
    """
    SELECT stream_key,
           max(coalesce(nullif(from_name, ''), from_addr))  AS display_name,
           max(from_addr)                                    AS from_addr,
           max(list_id)                                      AS list_id,
           count(*)                                          AS msg_count,
           count(*) FILTER (WHERE NOT seen)                  AS unread_count,
           count(*) FILTER (WHERE folder_role = 'spam')      AS spam_count,
           min(date_sent)                                    AS first_seen_at,
           max(date_sent)                                    AS last_seen_at,
           max(list_unsubscribe)                             AS unsubscribe_url,
           max(list_unsubscribe_mailto)                      AS unsubscribe_mailto,
           bool_or(one_click)                                AS one_click
    FROM mail_messages
    WHERE account_id = :account_id AND stream_key <> ''
    GROUP BY stream_key
    """
)


async def rebuild_streams(session: AsyncSession, account_id) -> int:
    """Пересчитать агрегаты по всем потокам ящика."""
    rows = (await session.execute(_AGGREGATE_SQL, {"account_id": account_id})).mappings().all()

    for row in rows:
        kind = classify_kind(
            list_id=row["list_id"] or "",
            from_addr=row["from_addr"] or "",
            msg_count=row["msg_count"],
            unread_count=row["unread_count"],
        )
        shared = {
            "display_name": (row["display_name"] or "")[:200],
            "kind": kind,
            "msg_count": row["msg_count"],
            "unread_count": row["unread_count"],
            "spam_count": row["spam_count"],
            "last_seen_at": row["last_seen_at"],
            "unsubscribe_url": row["unsubscribe_url"],
            "unsubscribe_mailto": row["unsubscribe_mailto"],
            "one_click": bool(row["one_click"]),
        }
        await session.execute(
            insert(MailStream)
            .values(
                id=uuid7(),
                account_id=account_id,
                stream_key=row["stream_key"],
                first_seen_at=row["first_seen_at"],
                **shared,
            )
            .on_conflict_do_update(
                constraint="uq_mail_streams_account_key", set_=shared
            )
        )
    await session.commit()
    return len(rows)


async def current_decision(session: AsyncSession, stream_id) -> str | None:
    """Последнее решение по потоку — именно оно не даёт предложить поток второй раз."""
    return (
        await session.execute(
            select(MailDecision.decision)
            .where(MailDecision.stream_id == stream_id)
            .order_by(MailDecision.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def decide(
    session: AsyncSession, stream_id, *, decision: str, by: str, reason: str = ""
) -> None:
    if decision not in DECISIONS:
        raise DecisionError(f"неизвестное решение: {decision}")
    session.add(
        MailDecision(
            id=uuid7(), stream_id=stream_id, decision=decision, decided_by=by, reason=reason
        )
    )
    await session.commit()


async def queue_stream(session: AsyncSession, stream_id, *, reason: str, by: str = "agent") -> None:
    """Положить поток в очередь на отписку.

    Единственная запись, доступная агенту, — и она пишет в НАШУ таблицу, а не в ящик. Поток с уже
    принятым окончательным решением защищён: «оставить навсегда» агент перебить не может."""
    existing = await current_decision(session, stream_id)
    if existing in FINAL_DECISIONS:
        raise DecisionError(f"по потоку уже есть окончательное решение владельца: {existing}")
    await decide(session, stream_id, decision="queued", by=by, reason=reason)


async def list_streams(
    session: AsyncSession,
    *,
    account_id=None,
    kind: str | None = None,
    decision: str | None = None,
    limit: int = 500,
) -> list[dict]:
    query = select(MailStream)
    if account_id is not None:
        query = query.where(MailStream.account_id == account_id)
    if kind:
        query = query.where(MailStream.kind == kind)
    streams = (
        await session.execute(query.order_by(MailStream.msg_count.desc()).limit(limit))
    ).scalars().all()

    out: list[dict] = []
    for stream in streams:
        current = await current_decision(session, stream.id)
        if decision is not None and current != (decision or None):
            continue
        out.append(
            {
                "id": str(stream.id),
                "stream_key": stream.stream_key,
                "display_name": stream.display_name,
                "kind": stream.kind,
                "msg_count": stream.msg_count,
                "unread_count": stream.unread_count,
                "spam_count": stream.spam_count,
                "first_seen_at": stream.first_seen_at,
                "last_seen_at": stream.last_seen_at,
                "unsubscribe_url": stream.unsubscribe_url,
                "unsubscribe_mailto": stream.unsubscribe_mailto,
                "one_click": stream.one_click,
                "decision": current,
            }
        )
    return out


async def get_stream(session: AsyncSession, stream_id) -> MailStream | None:
    return (
        await session.execute(select(MailStream).where(MailStream.id == stream_id))
    ).scalar_one_or_none()


async def get_control(session: AsyncSession):
    """Рубильник недельного разбора. Строки нет → создаём выключенной."""
    from app.models.mail_control import MailControl

    control = (await session.execute(select(MailControl).limit(1))).scalar_one_or_none()
    if control is None:
        control = MailControl(id=uuid7(), hygiene_enabled=False, reason="")
        session.add(control)
        await session.commit()
        await session.refresh(control)
    return control


async def set_hygiene_enabled(session: AsyncSession, *, enabled: bool, reason: str = ""):
    control = await get_control(session)
    control.hygiene_enabled = enabled
    control.reason = reason
    await session.commit()
    await session.refresh(control)
    return control
