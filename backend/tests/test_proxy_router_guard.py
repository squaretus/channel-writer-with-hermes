"""llm-прокси роут: устойчивость парсинга тела (S7) — битый JSON → 400, не-объект → 400,
крупное тело → 413. Прокси-логику (proxy_chat) не трогаем — эти проверки срабатывают ДО неё.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import llm_proxy_router


def _client(monkeypatch):
    async def _stub(body):
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": True})

    monkeypatch.setattr(llm_proxy_router, "proxy_chat", _stub)
    app = FastAPI()
    app.include_router(llm_proxy_router.router)
    return TestClient(app)


def test_битый_json_даёт_400(monkeypatch):
    c = _client(monkeypatch)
    r = c.post("/llmproxy/v1/chat/completions", content=b"{not json")
    assert r.status_code == 400


def test_json_не_объект_даёт_400(monkeypatch):
    c = _client(monkeypatch)
    r = c.post("/llmproxy/v1/chat/completions", content=b"[1, 2, 3]")
    assert r.status_code == 400


def test_крупное_тело_даёт_413(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "proxy_max_body_bytes", 10)
    c = _client(monkeypatch)
    r = c.post("/llmproxy/v1/chat/completions", content=b'{"messages": [] , "x": "aaaaaaaaaa"}')
    assert r.status_code == 413


def test_валидный_объект_проходит(monkeypatch):
    c = _client(monkeypatch)
    r = c.post("/llmproxy/v1/chat/completions", json={"messages": []})
    assert r.status_code == 200
