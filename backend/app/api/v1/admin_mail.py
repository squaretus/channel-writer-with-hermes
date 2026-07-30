"""Админ-роутер экрана «Почта»: ящики, очередь на отписку, реестр потоков.

Чтения писем здесь нет и не будет: это не почтовый клиент. Владелец читает почту в своей почте,
а ищет по ней через агента. Экран нужен ровно для одного — разобрать очередь, которую собрал агент."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.mail_account import MailAccount
from app.models.mail_message import MailMessage
from app.schemas.mail import (
    MailAccountCreate,
    MailAccountOut,
    MailAccountUpdate,
    MailActionResult,
    MailHygieneUpdate,
    MailOverviewOut,
    MailPresetOut,
    MailStreamOut,
    MailTestRequest,
    MailTestResult,
)
from app.services import mail_accounts, secrets_box, mail_streams, mail_unsubscribe

from ...database import get_session

router = APIRouter(prefix="/admin/mail", tags=["mail"])


async def _stream_or_404(session: AsyncSession, stream_id: uuid.UUID):
    stream = await mail_streams.get_stream(session, stream_id)
    if stream is None:
        raise HTTPException(status_code=404, detail="поток не найден")
    return stream


def _to_out(row: dict, stream=None) -> MailStreamOut:
    can, why = (False, "поток не найден")
    if stream is not None:
        can, why = mail_unsubscribe.can_one_click(stream)
    return MailStreamOut(**row, can_one_click=can, blocked_reason=why)


@router.get("/overview", response_model=MailOverviewOut)
async def overview(session: AsyncSession = Depends(get_session)):
    accounts = (await session.execute(select(MailAccount))).scalars().all()
    out: list[MailAccountOut] = []
    for acc in accounts:
        total = int(
            (
                await session.execute(
                    select(func.count()).select_from(MailMessage).where(
                        MailMessage.account_id == acc.id
                    )
                )
            ).scalar_one()
        )
        pending = int(
            (
                await session.execute(
                    select(func.count()).select_from(MailMessage).where(
                        MailMessage.account_id == acc.id, MailMessage.body_text.is_(None)
                    )
                )
            ).scalar_one()
        )
        out.append(
            MailAccountOut(
                id=str(acc.id),
                label=acc.label,
                email=acc.email,
                enabled=acc.enabled,
                last_sync_at=acc.last_sync_at,
                last_error=acc.last_error,
                total_messages=total,
                without_body=pending,
                folders=len(acc.sync_state or {}),
                imap_host=acc.imap_host,
                provider=acc.provider,
            )
        )

    queued = await mail_streams.list_streams(session, decision="queued")
    control = await mail_streams.get_control(session)
    return MailOverviewOut(
        hygiene_enabled=control.hygiene_enabled,
        secret_key_ready=secrets_box.has_key(),
        accounts=out,
        queued=len(queued),
    )


@router.post("/hygiene", response_model=MailActionResult)
async def set_hygiene(body: MailHygieneUpdate, session: AsyncSession = Depends(get_session)):
    """Включить/выключить недельный разбор. Живёт в БД, применяется к следующему проходу сразу."""
    await mail_streams.set_hygiene_enabled(session, enabled=body.enabled, reason=body.reason)
    return MailActionResult(ok=True)


@router.get("/presets", response_model=list[MailPresetOut])
async def presets():
    """Известные провайдеры: чтобы владелец не вспоминал IMAP-хосты наизусть."""
    return [
        MailPresetOut(
            provider=p.provider, title=p.title, imap_host=p.imap_host,
            imap_port=p.imap_port, hint=p.hint,
        )
        for p in mail_accounts.PRESETS
    ]


@router.post("/accounts/test", response_model=MailTestResult)
async def test_account(body: MailTestRequest):
    """Проверить подключение ДО сохранения: логин + список папок с распознанными ролями."""
    preset = mail_accounts.preset_for(body.email)
    host = body.imap_host.strip() or (preset.imap_host if preset else "")
    if not host:
        return MailTestResult(ok=False, error="не удалось определить IMAP-хост, укажи вручную")
    return MailTestResult(
        **await mail_accounts.test_connection(
            email=body.email, password=body.password,
            imap_host=host, imap_port=body.imap_port or (preset.imap_port if preset else 993),
        )
    )


@router.post("/accounts", response_model=MailAccountOut, status_code=201)
async def create_account(body: MailAccountCreate, session: AsyncSession = Depends(get_session)):
    try:
        account = await mail_accounts.create_account(
            session, label=body.label, email=body.email, password=body.password,
            imap_host=body.imap_host, imap_port=body.imap_port,
        )
    except mail_accounts.MailAccountError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return MailAccountOut(
        id=str(account.id), label=account.label, email=account.email, enabled=account.enabled,
        last_sync_at=account.last_sync_at, last_error=account.last_error,
        imap_host=account.imap_host, provider=account.provider,
    )


@router.patch("/accounts/{account_id}", response_model=MailActionResult)
async def update_account(
    account_id: uuid.UUID, body: MailAccountUpdate, session: AsyncSession = Depends(get_session)
):
    try:
        await mail_accounts.update_account(
            session, account_id, label=body.label, password=body.password, enabled=body.enabled
        )
    except mail_accounts.MailAccountError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return MailActionResult(ok=True)


@router.delete("/accounts/{account_id}", response_model=MailActionResult)
async def delete_account(account_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """Удаляет НАШУ копию ящика (письма, потоки, решения). В самом ящике ничего не меняется."""
    try:
        await mail_accounts.delete_account(session, account_id)
    except mail_accounts.MailAccountError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return MailActionResult(ok=True)


@router.get("/streams", response_model=list[MailStreamOut])
async def streams(
    kind: str | None = Query(None),
    decision: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
):
    rows = await mail_streams.list_streams(session, kind=kind, decision=decision)
    out = []
    for row in rows:
        stream = await mail_streams.get_stream(session, uuid.UUID(row["id"]))
        out.append(_to_out(row, stream))
    return out


@router.post("/streams/{stream_id}/unsubscribe", response_model=MailActionResult)
async def unsubscribe(stream_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    stream = await _stream_or_404(session, stream_id)
    result = await mail_unsubscribe.one_click(session, stream)
    return MailActionResult(**result) if "ok" in result else MailActionResult(ok=False)


@router.post("/streams/{stream_id}/keep", response_model=MailActionResult)
async def keep(stream_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    await _stream_or_404(session, stream_id)
    await mail_streams.decide(session, stream_id, decision="keep_forever", by="owner")
    return MailActionResult(ok=True)


@router.post("/streams/{stream_id}/mark-unsubscribed", response_model=MailActionResult)
async def mark_unsubscribed(stream_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """Владелец отписался сам (веб-форма или mailto) — зафиксировать факт, чтобы поток не всплыл."""
    await _stream_or_404(session, stream_id)
    await mail_streams.decide(session, stream_id, decision="unsubscribed", by="owner")
    return MailActionResult(ok=True)


@router.get("/filter-rules")
async def filter_rules(session: AsyncSession = Depends(get_session)):
    """Готовые правила Gmail для импорта. Ничего не удаляют — только архивируют входящее."""
    rows = await mail_streams.list_streams(session, decision="unsubscribed")
    xml = mail_unsubscribe.filter_rules_xml(rows)
    return Response(
        content=xml,
        media_type="application/atom+xml",
        headers={"Content-Disposition": 'attachment; filename="mail-filters.xml"'},
    )


@router.post("/sync", response_model=MailActionResult)
async def sync_now(session: AsyncSession = Depends(get_session)):
    """Поставить синк в очередь. Синхронно не тянем — проход может идти минутами."""
    enabled = (
        await session.execute(select(MailAccount).where(MailAccount.enabled.is_(True)).limit(1))
    ).scalar_one_or_none()
    if enabled is None:
        return MailActionResult(ok=False, error="нет включённых ящиков")
    from app.tasks.mail_sync import sync_mail

    await sync_mail.defer_async(timestamp=0)
    return MailActionResult(ok=True)
