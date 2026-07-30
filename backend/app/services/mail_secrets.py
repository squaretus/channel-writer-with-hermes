"""Шифрование паролей почтовых ящиков (Fernet).

Пароль приложения лежит в БД зашифрованным, ключ — `MAIL_SECRET_KEY` в `.env`. Это позволяет
заводить ящик формой в админке: без правки `.env` и без рестарта контейнеров.

Ключ выдаётся ТОЛЬКО тем, кому он нужен: `backend` (форма и проверка подключения) и `worker` (синк).
Агентский `mcp-personal-mail` ключа не получает и расшифровать пароль не может в принципе — то есть
креды ящиков физически отсутствуют в контуре, который разговаривает с агентом.

Про хранение в БД: сама переписка уже лежит в этой же базе и куда чувствительнее пароля, так что
шифрованный пароль рядом с ней ничего практически не ухудшает, а неудобство «ящик заводится правкой
инфраструктуры» убирает целиком.
"""
from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


class MailSecretError(RuntimeError):
    """Ключ не настроен или пароль не расшифровывается."""


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = (settings.mail_secret_key or "").strip()
    if not key:
        raise MailSecretError(
            "MAIL_SECRET_KEY не задан — сгенерируй ключ и добавь его в .env "
            "(python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\")"
        )
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as e:
        raise MailSecretError(f"MAIL_SECRET_KEY некорректен: {e}") from e


def has_key() -> bool:
    """Настроен ли ключ. Нужно UI, чтобы объяснить, почему форма недоступна."""
    try:
        _fernet()
    except MailSecretError:
        return False
    return True


def encrypt(password: str) -> str:
    if not (password or "").strip():
        raise MailSecretError("пустой пароль")
    return _fernet().encrypt(password.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt((token or "").encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError) as e:
        raise MailSecretError(
            "не удалось расшифровать пароль ящика: ключ MAIL_SECRET_KEY сменился или запись битая"
        ) from e
