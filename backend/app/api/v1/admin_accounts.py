"""Админ-роутер аккаунтов: список / регистрация по бандлу / загрузка бандла / удаление."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import settings
from ...database import get_session
from ...models.account import Account
from ...schemas.account import AccountCreate, AccountOut
from ...services import accounts as accounts_svc
from ...services import onboarding

router = APIRouter(prefix="/admin", tags=["accounts"])


@router.get("/accounts", response_model=list[AccountOut])
async def list_accounts(session: AsyncSession = Depends(get_session)):
    out: list[AccountOut] = []
    for acc in await accounts_svc.list_accounts(session):
        eff = accounts_svc.effective_account_status(acc)
        item = AccountOut.model_validate(acc)
        item.status = eff.status
        item.last_error = eff.last_error
        out.append(item)
    return out


@router.post("/accounts", response_model=AccountOut, status_code=201)
async def create_account(body: AccountCreate, session: AsyncSession = Depends(get_session)):
    return await accounts_svc.create_account(
        session,
        label=body.label,
        bundle_dir=body.bundle_dir,
        account_ref=body.account_ref,
        use_proxy=body.use_proxy,
        proxy_type=body.proxy_type,
    )


@router.post("/accounts/upload", response_model=AccountOut, status_code=201)
async def upload_account(
    creds: UploadFile = File(..., description="<id>.json — креды аккаунта (app_id/app_hash)"),
    session_file: UploadFile = File(..., description="<id>_telethon.session — рабочая сессия"),
    label: str = Form(""),
    use_proxy: bool = Form(False),
    proxy_type: str = Form(""),
    tdata: UploadFile | None = File(None, description="опц. <id>_tdata.zip"),
    pyrogram: UploadFile | None = File(None, description="опц. <id>_pyrogram.session"),
    session: AsyncSession = Depends(get_session),
):
    """Онбординг аккаунта из загруженного бандла parse_tg.

    Backend только валидирует и раскладывает файлы; онлайн-статус выставит listener
    при коннекте (единственная граница Telethon).
    """
    for f in (creds, session_file, tdata, pyrogram):
        if f is not None and f.size is not None and f.size > settings.upload_max_bytes:
            raise HTTPException(status_code=413, detail=f"файл {f.filename} превышает лимит размера")
    creds_raw = await creds.read()
    session_raw = await session_file.read()
    try:
        creds_data = onboarding.parse_creds(creds_raw)
    except onboarding.BundleError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not onboarding.is_telethon_session(session_raw):
        raise HTTPException(status_code=400, detail="файл сессии не похож на Telethon-сессию (ожидался SQLite)")

    ref = onboarding.derive_ref(creds_data, creds.filename)
    if await accounts_svc.get_by_ref(session, ref) is not None:
        raise HTTPException(status_code=409, detail=f"аккаунт {ref} уже добавлен")

    extras: dict[str, bytes] = {}
    if tdata is not None:
        extras[tdata.filename or f"{ref}_tdata.zip"] = await tdata.read()
    if pyrogram is not None:
        extras[pyrogram.filename or f"{ref}_pyrogram.session"] = await pyrogram.read()

    bundle_dir = onboarding.store_bundle(
        settings.bundles_dir, ref, creds_raw=creds_raw, session_raw=session_raw, extras=extras
    )
    return await accounts_svc.create_account(
        session,
        label=(label.strip() or onboarding.default_label(creds_data, ref)),
        bundle_dir=bundle_dir,
        account_ref=ref,
        use_proxy=use_proxy,
        proxy_type=(proxy_type.strip() or onboarding.default_proxy_type(creds_data)),
        tg_user_id=str(creds_data.get("id") or creds_data.get("user_id") or "") or None,
        tg_username=creds_data.get("username"),
    )


@router.delete("/accounts/{account_id}")
async def delete_account(account_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    ok = await accounts_svc.delete_account(session, account_id)
    if not ok:
        raise HTTPException(status_code=404, detail="account not found")
    return {"ok": True}


@router.post("/accounts/{account_id}/reconnect", response_model=AccountOut)
async def reconnect_account(account_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """Форс переподключения аккаунта: ставит сигнал listener'у (тот переподнимет сессию сразу).
    Если listener не подаёт свежий heartbeat — переподключать некому, отвечаем 503."""
    acc = await session.get(Account, account_id)
    if acc is None:
        raise HTTPException(status_code=404, detail="account not found")
    if accounts_svc.listener_is_stale(acc):
        raise HTTPException(
            status_code=503,
            detail="listener недоступен — переподключение невозможно, пока listener не поднимется",
        )
    return await accounts_svc.request_reconnect(session, account_id)
