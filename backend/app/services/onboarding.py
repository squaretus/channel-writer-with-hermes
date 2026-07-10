"""Онбординг аккаунта из загруженного бандла (формат parse_tg) — pure-логика.

Никакой сети: только структурная валидация файлов и раскладка их в writable-каталог
бандлов под именами, которые ждёт ``telegram/bundle.load_bundle``. Коннект и проверку
авторизации делает listener — единственная граница Telethon.
"""
from __future__ import annotations

import json
from pathlib import Path

# Заголовок файла SQLite: Telethon хранит сессию именно в SQLite.
_SQLITE_MAGIC = b"SQLite format 3\x00"
# Конвенция PySocks (как в bundle.parse_proxy): числовой тип прокси → строка.
_PROXY_TYPES = {1: "socks4", 2: "socks5", 3: "http"}


class BundleError(ValueError):
    """Загруженный бандл не проходит структурную валидацию."""


def parse_creds(raw: bytes) -> dict:
    """Разбирает <id>.json бандла. Требует непустые app_id и app_hash."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise BundleError("файл кредов не является валидным JSON") from e
    if not isinstance(data, dict) or not data.get("app_id") or not data.get("app_hash"):
        raise BundleError("в кредах нет app_id/app_hash — это не бандл аккаунта")
    return data


def is_telethon_session(raw: bytes) -> bool:
    """Файл сессии Telethon — база SQLite; проверяем сигнатуру заголовка."""
    return raw.startswith(_SQLITE_MAGIC)


def derive_ref(creds: dict, creds_filename: str | None) -> str:
    """Стабильный ref аккаунта: id из кредов, иначе имя файла кредов без расширения."""
    ref = creds.get("id") or creds.get("user_id") or Path(creds_filename or "").stem
    ref = str(ref).strip()
    if not ref:
        raise BundleError("не удалось определить id аккаунта")
    return ref


def default_label(creds: dict, ref: str) -> str:
    """Дефолтная метка, если пользователь не задал: username → имя → acc <ref>."""
    return str(creds.get("username") or creds.get("first_name") or f"acc {ref}").strip()


def default_proxy_type(creds: dict) -> str:
    """Тип прокси из кредов (если есть список proxy), иначе пусто."""
    raw = creds.get("proxy")
    if isinstance(raw, list) and raw:
        return _PROXY_TYPES.get(raw[0], "socks5")
    return ""


def store_bundle(
    bundles_root: str,
    ref: str,
    *,
    creds_raw: bytes,
    session_raw: bytes,
    extras: dict[str, bytes] | None = None,
) -> str:
    """Кладёт бандл в <bundles_root>/<ref>/ под именами load_bundle (<ref>.json, <ref>_telethon.session).

    Дополнительные файлы (tdata.zip, pyrogram.session) сохраняются рядом под своими именами.
    Возвращает путь каталога — это и есть ``bundle_dir`` аккаунта.
    """
    d = Path(bundles_root) / ref
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{ref}.json").write_bytes(creds_raw)
    (d / f"{ref}_telethon.session").write_bytes(session_raw)
    for name, blob in (extras or {}).items():
        safe = Path(name).name  # только имя файла — без обхода каталога
        if safe:
            (d / safe).write_bytes(blob)
    return str(d)
