"""Онбординг-загрузка: файл больше лимита → 413 ДО чтения/разбора (S8).

get_session переопределён заглушкой — проверка размера срабатывает раньше обращения к БД.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import admin_accounts
from app.database import get_session


def _client(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "upload_max_bytes", 10)

    app = FastAPI()
    app.include_router(admin_accounts.router)

    async def _fake_session():
        yield None

    app.dependency_overrides[get_session] = _fake_session
    return TestClient(app)


def test_крупный_файл_отклоняется_413(monkeypatch):
    c = _client(monkeypatch)
    big = b"x" * 50
    r = c.post(
        "/admin/accounts/upload",
        files={
            "creds": ("1.json", big, "application/json"),
            "session_file": ("1_telethon.session", big, "application/octet-stream"),
        },
    )
    assert r.status_code == 413
