"""Шифрование секретов приложения (Fernet). ОДИН ключ на всё: `APP_SECRET_KEY` в `.env`.

Заводить отдельный ключ под каждую фичу — плохо: их становится двадцать, и никто не помнит, какой
где. Здесь общий сейф; первым его пользователем стали пароли почтовых ящиков, следующими логично
станут api-ключи LLM-провайдеров (сейчас они лежат в БД открытым текстом).

Ключ раздаётся не всем, и это несущее свойство, а не мелочь: его получают `backend` и `worker`,
а агентские контейнеры (`mcp-*`) — нет. Поэтому контур, который разговаривает с агентом,
расшифровать пароль ящика не может в принципе.
"""
from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


class SecretBoxError(RuntimeError):
    """Ключ не настроен или значение не расшифровывается."""


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = (settings.app_secret_key or "").strip()
    if not key:
        raise SecretBoxError(
            "APP_SECRET_KEY не задан — сгенерируй ключ и добавь его в .env "
            "(python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\")"
        )
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as e:
        raise SecretBoxError(f"APP_SECRET_KEY некорректен: {e}") from e


def has_key() -> bool:
    """Настроен ли ключ. Нужно UI, чтобы объяснить, почему форма недоступна."""
    try:
        _fernet()
    except SecretBoxError:
        return False
    return True


def encrypt(password: str) -> str:
    if not (password or "").strip():
        raise SecretBoxError("пустое значение")
    return _fernet().encrypt(password.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt((token or "").encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError) as e:
        raise SecretBoxError(
            "не удалось расшифровать: ключ APP_SECRET_KEY сменился или запись битая"
        ) from e
