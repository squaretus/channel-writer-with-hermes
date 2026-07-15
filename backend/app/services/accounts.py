"""Операции с аккаунтами: список, создание, удаление, статус, сид дефолтного."""
from __future__ import annotations

import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models.account import Account


def _cleanup_bundle(bundle_dir: str) -> None:
    """Удаляет каталог загруженного бандла (секреты) — только если он внутри BUNDLES_DIR.

    Сид дефолтного аккаунта живёт в смонтированном /parse_tg (вне BUNDLES_DIR) → не трогаем.
    """
    try:
        root = Path(settings.bundles_dir).resolve()
        d = Path(bundle_dir).resolve()
        if d != root and root in d.parents:
            shutil.rmtree(d, ignore_errors=True)
    except Exception:  # noqa: BLE001 — очистка бандла не должна ломать удаление аккаунта
        pass


async def list_accounts(session: AsyncSession) -> list[Account]:
    return list((await session.execute(select(Account).order_by(Account.added_at))).scalars().all())


async def create_account(
    session: AsyncSession,
    *,
    label: str,
    bundle_dir: str,
    account_ref: str,
    use_proxy: bool = False,
    proxy_type: str = "",
    tg_user_id: str | None = None,
    tg_username: str | None = None,
) -> Account:
    acc = Account(
        label=label, bundle_dir=bundle_dir, account_ref=account_ref,
        use_proxy=use_proxy, proxy_type=proxy_type,
        tg_user_id=tg_user_id, tg_username=tg_username,
    )
    session.add(acc)
    await session.commit()
    await session.refresh(acc)
    return acc


async def get_by_ref(session: AsyncSession, account_ref: str) -> Account | None:
    return (
        await session.execute(select(Account).where(Account.account_ref == account_ref))
    ).scalar_one_or_none()


async def delete_account(session: AsyncSession, account_id: uuid.UUID) -> bool:
    acc = await session.get(Account, account_id)
    if acc is None:
        return False
    bundle_dir = acc.bundle_dir
    await session.delete(acc)
    await session.commit()
    _cleanup_bundle(bundle_dir)
    return True


async def set_status(
    session: AsyncSession,
    account_id: uuid.UUID,
    status: str,
    *,
    last_error: str | None = None,
    tg_user_id: str | None = None,
    tg_username: str | None = None,
) -> None:
    values: dict = {"status": status, "last_error": last_error}
    if tg_user_id is not None:
        values["tg_user_id"] = tg_user_id
    if tg_username is not None:
        values["tg_username"] = tg_username
    await session.execute(update(Account).where(Account.id == account_id).values(**values))
    await session.commit()


async def request_reconnect(session: AsyncSession, account_id: uuid.UUID) -> Account | None:
    """Ручной форс переподключения из админки: помечаем аккаунт и ставим флаг-сигнал listener'у.

    API-процесс не держит живой Telethon-клиент, поэтому только пишет сигнал в БД; фактическое
    переподнятие делает listener, считав reconnect_requested_at. None — если аккаунта нет.
    """
    acc = await session.get(Account, account_id)
    if acc is None:
        return None
    acc.status = "reconnecting"
    acc.last_error = None
    acc.reconnect_requested_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(acc)
    return acc


async def clear_reconnect_request(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Снять флаг форса (listener зовёт после обработки, до переподнятия)."""
    await session.execute(
        update(Account).where(Account.id == account_id).values(reconnect_requested_at=None)
    )
    await session.commit()


async def get_or_seed_default(
    session: AsyncSession,
    *,
    label: str,
    bundle_dir: str,
    account_ref: str,
    use_proxy: bool,
    proxy_type: str,
) -> Account:
    existing = (
        await session.execute(select(Account).where(Account.account_ref == account_ref))
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    return await create_account(
        session, label=label, bundle_dir=bundle_dir, account_ref=account_ref,
        use_proxy=use_proxy, proxy_type=proxy_type,
    )


_HEARTBEAT_MAX_AGE = timedelta(seconds=30)
_LIVE_STATUSES = {"online", "reconnecting"}


@dataclass
class EffectiveStatus:
    status: str
    last_error: str | None


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def listener_is_stale(account: Account, *, now: datetime | None = None) -> bool:
    """listener не подаёт свежий heartbeat → его считаем недоступным (сессии не живут)."""
    now = now or datetime.now(timezone.utc)
    hb = _aware(account.listener_heartbeat_at)
    return hb is None or now - hb > _HEARTBEAT_MAX_AGE


def effective_account_status(account: Account, *, now: datetime | None = None) -> EffectiveStatus:
    """Эффективный статус: сохранённый online/reconnecting без свежего heartbeat listener'а
    показывается как offline (иначе UI навсегда залипает на reconnecting при мёртвом listener'е)."""
    now = now or datetime.now(timezone.utc)
    if account.status in _LIVE_STATUSES and listener_is_stale(account, now=now):
        return EffectiveStatus(status="offline", last_error="listener недоступен (нет свежего heartbeat)")
    return EffectiveStatus(status=account.status, last_error=account.last_error)


async def touch_listener_heartbeat(session: AsyncSession, account_ids) -> None:
    """Обновить heartbeat listener'а у активных аккаунтов (раз в reconcile-цикл)."""
    ids = list(account_ids or [])
    if not ids:
        return
    await session.execute(
        update(Account).where(Account.id.in_(ids)).values(listener_heartbeat_at=datetime.now(timezone.utc))
    )
    await session.commit()
