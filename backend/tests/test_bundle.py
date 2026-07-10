"""Тесты разбора бандла аккаунта (parse_tg) — pure, без сети."""
import json

from app.telegram.bundle import load_bundle, parse_proxy


def test_parse_proxy_maps_int_type_to_string():
    """Целочисленный тип прокси раскладывается в dict для Telethon (3 → http по PySocks)"""
    raw = [3, "74.81.81.81", 823, True, "user", "pass"]
    proxy = parse_proxy(raw)
    assert proxy == {
        "proxy_type": "http",
        "addr": "74.81.81.81",
        "port": 823,
        "rdns": True,
        "username": "user",
        "password": "pass",
    }


def test_parse_proxy_override_wins():
    """override типа перебивает значение из бандла"""
    assert parse_proxy([3, "h", 1], override="socks5")["proxy_type"] == "socks5"


def test_parse_proxy_empty_returns_none():
    """Пустой прокси → None (режим без прокси)"""
    assert parse_proxy(None) is None
    assert parse_proxy([]) is None


def test_load_bundle_extracts_creds_session_and_proxy(tmp_path):
    """load_bundle достаёт app_id/app_hash, путь к файловой сессии и прокси"""
    acc = "242003537"
    (tmp_path / f"{acc}.json").write_text(
        json.dumps({"app_id": 12345, "app_hash": "abc", "proxy": [2, "1.2.3.4", 1080, True, "u", "p"]}),
        encoding="utf-8",
    )
    b = load_bundle(str(tmp_path), acc)
    assert b["api_id"] == 12345
    assert b["api_hash"] == "abc"
    assert b["session"].endswith(f"{acc}_telethon"), "сессия — путь без расширения .session"
    assert b["proxy"]["proxy_type"] == "socks5"
    assert b["proxy"]["addr"] == "1.2.3.4"
