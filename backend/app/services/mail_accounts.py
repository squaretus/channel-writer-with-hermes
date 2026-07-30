"""Заведение и проверка почтовых ящиков.

Ящик добавляется формой в админке: владелец вводит адрес и пароль приложения, IMAP-хост
подставляется по домену. Пароль шифруется (`mail_secrets`) и ложится в БД — правки `.env` и
рестарта контейнеров не требуется.

Проверка подключения логинится и возвращает список папок с распознанными ролями: сразу видно, верно
ли определились Спам и Корзина у конкретного провайдера, — это главное, что ломается между Gmail,
Яндексом и iCloud.
"""
from __future__ import annotations

import asyncio
import uuid as uuid_mod
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7

from app.mail import client as mail_client
from app.models.mail_account import MailAccount
from app.services import mail_secrets


class MailAccountError(ValueError):
    """Некорректные данные ящика или конфликт с уже заведённым."""


@dataclass(frozen=True, slots=True)
class Preset:
    provider: str
    title: str
    imap_host: str
    imap_port: int
    hint: str


# Домен → преднастройка. Порт везде 993 (IMAP over TLS), но хосты разные и наизусть их никто не помнит.
PRESETS: tuple[Preset, ...] = (
    Preset("gmail", "Gmail", "imap.gmail.com", 993,
           "Нужна включённая двухэтапная аутентификация и пароль приложения "
           "(myaccount.google.com/apppasswords). Обычный пароль не подойдёт."),
    Preset("yandex", "Яндекс", "imap.yandex.ru", 993,
           "Сначала включи IMAP в настройках Яндекс.Почты, потом заведи пароль приложения."),
    Preset("mailru", "Mail.ru", "imap.mail.ru", 993,
           "Нужен пароль для внешнего приложения из настроек безопасности."),
    Preset("icloud", "iCloud", "imap.mail.me.com", 993,
           "Нужен app-specific password из appleid.apple.com."),
    Preset("outlook", "Outlook", "outlook.office365.com", 993,
           "Может потребоваться разрешить IMAP в настройках учётной записи."),
)

_DOMAIN_MAP: dict[str, Preset] = {
    "gmail.com": PRESETS[0],
    "googlemail.com": PRESETS[0],
    "yandex.ru": PRESETS[1],
    "yandex.com": PRESETS[1],
    "ya.ru": PRESETS[1],
    "mail.ru": PRESETS[2],
    "inbox.ru": PRESETS[2],
    "bk.ru": PRESETS[2],
    "list.ru": PRESETS[2],
    "internet.ru": PRESETS[2],
    "icloud.com": PRESETS[3],
    "me.com": PRESETS[3],
    "mac.com": PRESETS[3],
    "outlook.com": PRESETS[4],
    "hotmail.com": PRESETS[4],
    "live.com": PRESETS[4],
}


def preset_for(email: str) -> Preset | None:
    """ЧИСТАЯ: преднастройка по домену адреса."""
    _, _, domain = (email or "").strip().lower().partition("@")
    return _DOMAIN_MAP.get(domain)


@dataclass(frozen=True, slots=True)
class _Probe:
    """Минимальный объект под интерфейс клиента — проверяем ДО записи в БД."""

    email: str
    imap_host: str
    imap_port: int


def humanize_error(raw: str) -> str:
    """Сырой ответ IMAP → внятная причина.

    Провайдеры отдают один и тот же `AUTHENTICATIONFAILED` и на неверный пароль, и на выключенный
    IMAP — а это совершенно разные действия владельца. Яндекс в этом случае даже пишет обе причины
    в одну строку, поэтому разводим их сами."""
    low = (raw or "").lower()
    if "imap is disabled" in low or "imap disabled" in low:
        return (
            "IMAP выключен в настройках почты либо пароль неверный. У Яндекса и Mail.ru IMAP надо "
            "сначала включить в настройках, и только потом заводить пароль приложения."
        )
    if "authenticationfailed" in low or "invalid credentials" in low or "auth" in low:
        return (
            "Не приняли пароль. Нужен именно пароль приложения, а не обычный пароль от почты; "
            "у Gmail для этого требуется включённая двухэтапная аутентификация."
        )
    if "name or service not known" in low or "nodename" in low or "getaddrinfo" in low:
        return "Не резолвится IMAP-хост — проверь адрес сервера."
    if "timed out" in low or "timeout" in low:
        return "Сервер не ответил вовремя — проверь хост и порт."
    return raw


async def test_connection(*, email: str, password: str, imap_host: str, imap_port: int) -> dict:
    """Залогиниться и вернуть папки с ролями. Ничего не пишет ни в БД, ни в ящик."""
    probe = _Probe(email=email.strip(), imap_host=imap_host.strip(), imap_port=int(imap_port))
    try:
        folders = await asyncio.to_thread(mail_client.list_folders, probe, password)
    except mail_client.MailAccessError as e:
        return {"ok": False, "error": humanize_error(str(e)), "folders": []}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": humanize_error(f"не удалось подключиться: {e}"), "folders": []}

    known = {f.role for f in folders}
    warnings = []
    if "spam" not in known:
        warnings.append("папка со спамом не распозналась — разбор спама работать не будет")
    if "inbox" not in known:
        warnings.append("входящие не распознались, проверь хост")

    return {
        "ok": True,
        "error": "",
        "folders": [{"name": f.name, "role": f.role} for f in folders],
        "warnings": warnings,
    }


async def create_account(
    session: AsyncSession,
    *,
    label: str,
    email: str,
    password: str,
    imap_host: str = "",
    imap_port: int = 993,
) -> MailAccount:
    email = (email or "").strip().lower()
    if "@" not in email:
        raise MailAccountError("некорректный адрес")
    if not (password or "").strip():
        raise MailAccountError("нужен пароль приложения")

    preset = preset_for(email)
    host = (imap_host or "").strip() or (preset.imap_host if preset else "")
    if not host:
        raise MailAccountError("не удалось определить IMAP-хост по домену — укажи его вручную")

    exists = (
        await session.execute(select(MailAccount).where(MailAccount.email == email))
    ).scalar_one_or_none()
    if exists is not None:
        raise MailAccountError(f"ящик {email} уже заведён")

    try:
        enc = mail_secrets.encrypt(password)
    except mail_secrets.MailSecretError as e:
        raise MailAccountError(str(e)) from e

    account = MailAccount(
        id=uuid7(),
        label=(label or "").strip() or email,
        email=email,
        imap_host=host,
        imap_port=int(imap_port or (preset.imap_port if preset else 993)),
        provider=preset.provider if preset else "other",
        password_enc=enc,
        enabled=True,
    )
    session.add(account)
    await session.commit()
    await session.refresh(account)
    return account


async def update_account(
    session: AsyncSession,
    account_id: uuid_mod.UUID,
    *,
    label: str | None = None,
    password: str | None = None,
    enabled: bool | None = None,
) -> MailAccount:
    account = (
        await session.execute(select(MailAccount).where(MailAccount.id == account_id))
    ).scalar_one_or_none()
    if account is None:
        raise MailAccountError("ящик не найден")

    if label is not None and label.strip():
        account.label = label.strip()
    if enabled is not None:
        account.enabled = enabled
    if password:
        try:
            account.password_enc = mail_secrets.encrypt(password)
        except mail_secrets.MailSecretError as e:
            raise MailAccountError(str(e)) from e
        account.last_error = ""

    await session.commit()
    await session.refresh(account)
    return account


async def delete_account(session: AsyncSession, account_id: uuid_mod.UUID) -> None:
    """Удалить ящик вместе со всеми его письмами и потоками (каскад в БД).

    Это удаление НАШЕЙ копии, в самом ящике ничего не происходит."""
    account = (
        await session.execute(select(MailAccount).where(MailAccount.id == account_id))
    ).scalar_one_or_none()
    if account is None:
        raise MailAccountError("ящик не найден")
    await session.delete(account)
    await session.commit()
