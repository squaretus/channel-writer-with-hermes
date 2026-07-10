"""Загрузка готового бандла аккаунта (формат parse_tg: <id>.json + <id>_telethon.session).

Pure-логика разбора (без сети). Прокси из бандла — socks5; по умолчанию использование
прокси управляется конфигом (пользователь выбрал коннект без прокси, приняв риск).
"""
from __future__ import annotations

import json
from pathlib import Path

# Конвенция PySocks / python-socks: целочисленный тип прокси → строка.
_PROXY_TYPES = {1: "socks4", 2: "socks5", 3: "http"}


def parse_proxy(raw, override: str | None = None) -> dict | None:
    """[type, host, port, rdns, user, pass] → dict для Telethon (python-socks).

    override (socks5/socks4/http) перебивает тип из бандла, если он распознан неверно
    (в бандле тип 3, но реально socks5 — проверено хендшейком).
    """
    if not raw:
        return None
    ptype = override or _PROXY_TYPES.get(raw[0], "socks5")
    proxy: dict = {"proxy_type": ptype, "addr": raw[1], "port": int(raw[2])}
    if len(raw) > 3:
        proxy["rdns"] = bool(raw[3])
    if len(raw) > 4 and raw[4]:
        proxy["username"] = raw[4]
    if len(raw) > 5 and raw[5]:
        proxy["password"] = raw[5]
    return proxy


def load_bundle(bundle_dir: str, account_id: str, proxy_override: str | None = None) -> dict:
    """Читает <id>.json, возвращает креды, путь к файловой сессии и прокси."""
    d = Path(bundle_dir)
    meta = json.loads((d / f"{account_id}.json").read_text(encoding="utf-8"))
    # Telethon сам добавит расширение .session к имени сессии.
    session = str(d / f"{account_id}_telethon")
    return {
        "api_id": int(meta["app_id"]),
        "api_hash": str(meta["app_hash"]),
        "session": session,
        "proxy": parse_proxy(meta.get("proxy"), proxy_override),
    }
