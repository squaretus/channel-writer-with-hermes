"""Синк почты в две фазы.

Заголовки тянутся за всю историю сразу — это дёшево, и именно они дают всю аналитику по рассылкам.
Тела идут отдельными фоновыми пачками от свежих к старым: бэкфилл на десятки тысяч писем иначе
занял бы часы и упёрся бы в эмбеддинги.

Курсор — UID на папку в ``mail_accounts.sync_state``. UID в IMAP монотонны внутри папки, поэтому
инкремент дешёвый и не требует повторного скана.

Сеть живёт только в ``app/mail/client.py``; здесь — оркестрация и запись в БД.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7

from app.config import settings
from app.mail import client as mail_client
from app.mail import normalize
from app.models.mail_account import MailAccount
from app.models.mail_message import MailMessage
from app.models.mail_sync_run import MailSyncRun
from app.services.secrets_box import decrypt


def _rows_from_envelopes(messages, *, account_id, folder: str, role: str) -> list[dict]:
    rows = []
    for msg in messages:
        fields = normalize.envelope_fields(msg, account_id=account_id, folder=folder, role=role)
        # core-insert не применяет ORM-дефолт: id задаём явно (конвенция проекта).
        fields["id"] = uuid7()
        rows.append(fields)
    return rows


def _dedupe_by_hash(rows: list[dict]) -> list[dict]:
    """ON CONFLICT не спасает от дублей ВНУТРИ одного INSERT — снимаем их заранее."""
    seen: set[str] = set()
    out = []
    for row in rows:
        if row["hash"] in seen:
            continue
        seen.add(row["hash"])
        out.append(row)
    return out


async def _insert_rows(session: AsyncSession, rows: list[dict]) -> int:
    if not rows:
        return 0
    stmt = (
        insert(MailMessage)
        .values(_dedupe_by_hash(rows))
        .on_conflict_do_nothing(constraint="uq_mail_messages_hash")
    )
    result = await session.execute(stmt)
    await session.commit()
    return int(result.rowcount or 0)


async def sync_headers(session: AsyncSession, account: MailAccount, password: str) -> tuple[int, int]:
    """Заголовки всех папок, включая Spam и Корзину. Возвращает ``(added, scanned)``.

    Одна битая папка не должна валить весь ящик: ошибка складывается в курсор этой папки, остальные
    продолжают синкаться."""
    folders = await asyncio.to_thread(mail_client.list_folders, account, password)
    state = dict(account.sync_state or {})
    added = scanned = 0

    for folder in folders:
        if folder.role in mail_client.SKIP_ROLES:
            continue
        cursor = dict(state.get(folder.name) or {})
        uid_from = int(cursor.get("uid_next") or 1)

        def pull(name=folder.name, start=uid_from) -> list:
            with mail_client.open_readonly(account, password, name) as box:
                out = []
                for msg in mail_client.fetch_envelopes(box, uid_from=start):
                    out.append(msg)
                    if len(out) >= settings.mail_envelope_cap:
                        break
                return out

        try:
            raw = await asyncio.to_thread(pull)
        except Exception as e:  # noqa: BLE001
            state[folder.name] = {**cursor, "role": folder.role, "error": str(e)[:300]}
            continue

        rows = _rows_from_envelopes(
            raw, account_id=account.id, folder=folder.name, role=folder.role
        )
        scanned += len(rows)
        added += await _insert_rows(session, rows)
        max_uid = max((int(r["uid"]) for r in rows if r["uid"].isdigit()), default=uid_from - 1)
        state[folder.name] = {"uid_next": max_uid + 1, "role": folder.role, "error": ""}

    await session.execute(
        update(MailAccount)
        .where(MailAccount.id == account.id)
        .values(sync_state=state, last_sync_at=datetime.now(timezone.utc), last_error="")
    )
    await session.commit()
    return added, scanned


async def sync_bodies(
    session: AsyncSession, account: MailAccount, password: str, *, limit: int
) -> int:
    """Дотянуть тела самых свежих писем без ``body_text``. Пачка ограничена — проход конечный."""
    rows = (
        await session.execute(
            select(MailMessage)
            .where(MailMessage.account_id == account.id, MailMessage.body_text.is_(None))
            .order_by(MailMessage.date_sent.desc().nullslast())
            .limit(limit)
        )
    ).scalars().all()
    if not rows:
        return 0

    by_folder: dict[str, list[MailMessage]] = {}
    for row in rows:
        by_folder.setdefault(row.folder, []).append(row)

    filled = 0
    for folder, batch in by_folder.items():
        uids = [r.uid for r in batch]

        def pull(name=folder, ids=uids) -> dict:
            with mail_client.open_readonly(account, password, name) as box:
                return {str(m.uid): m for m in mail_client.fetch_bodies(box, ids)}

        try:
            fetched = await asyncio.to_thread(pull)
        except Exception:  # noqa: BLE001
            continue

        for row in batch:
            msg = fetched.get(row.uid)
            if msg is None:
                continue
            row.body_text = normalize.body_text(msg.text or "", msg.html or "")
            filled += 1
        await session.commit()
    return filled


async def sync_account(session: AsyncSession, account: MailAccount) -> None:
    """Один ящик: заголовки → тела → пересчёт потоков. Каждая фаза пишет свою строку прогона."""
    from app.services.mail_streams import rebuild_streams

    password = decrypt(account.password_enc)

    for phase, run in (
        ("headers", lambda: sync_headers(session, account, password)),
        ("bodies", lambda: sync_bodies(session, account, password, limit=settings.mail_sync_batch)),
    ):
        try:
            result = await run()
            added = result[0] if isinstance(result, tuple) else result
            session.add(
                MailSyncRun(
                    id=uuid7(), account_id=account.id, phase=phase, status="ok", added=added
                )
            )
        except Exception as e:  # noqa: BLE001
            session.add(
                MailSyncRun(
                    id=uuid7(),
                    account_id=account.id,
                    phase=phase,
                    status="error",
                    error=str(e)[:2000],
                )
            )
            await session.execute(
                update(MailAccount)
                .where(MailAccount.id == account.id)
                .values(last_error=str(e)[:2000])
            )
        await session.commit()

    await rebuild_streams(session, account.id)


async def run_mail_cycle() -> None:
    """Проход по всем включённым ящикам.

    Отдельного глобального флага нет намеренно: выключателем служит сам ящик
    (`mail_accounts.enabled`), он редактируется из админки, и второй гейт поверх него только вводил
    бы в заблуждение. Нет ящиков — цикл ничего не делает."""
    from app.database import SessionLocal

    async with SessionLocal() as session:
        accounts = (
            await session.execute(select(MailAccount).where(MailAccount.enabled.is_(True)))
        ).scalars().all()

    for account in accounts:
        async with SessionLocal() as session:
            merged = await session.merge(account)
            await sync_account(session, merged)
