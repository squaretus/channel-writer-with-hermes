"""Кэш моделей в БД: GET отдаёт кэш без сети; refresh пишет кэш/fetched_at; ошибка сохраняет старый
кэш; нет ключа → error без сети. Границы (SessionLocal/list_models) — фейки/monkeypatch."""
import uuid

from app.services import model_cache


class _Ctx:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *a):
        return False


class _P:
    def __init__(self, **kw):
        self.provider_type = kw.get("provider_type", "ollama")
        self.base_url = kw.get("base_url", "http://u/v1")
        self.api_key = kw.get("api_key", "")
        self.category = kw.get("category", "chat")
        self.models_cache = kw.get("models_cache", [])
        self.models_fetched_at = None
        self.models_error = ""


class _Session:
    def __init__(self, p):
        self.p = p

    async def get(self, _m, _pid):
        return self.p

    async def commit(self):
        return None


async def test_refresh_writes_cache(monkeypatch):
    """Успешный fetch → models_cache + models_fetched_at, error пустой (ollama — без ключа)"""
    p = _P(provider_type="ollama")
    monkeypatch.setattr(model_cache, "SessionLocal", lambda: _Ctx(_Session(p)))

    async def fake_list(_c, *, kind, base_url, api_key, category):
        return [{"id": "m", "free": True}]

    monkeypatch.setattr(model_cache, "list_models", fake_list)
    await model_cache.refresh_provider_models(uuid.uuid4())
    assert p.models_cache == [{"id": "m", "free": True}]
    assert p.models_fetched_at is not None and p.models_error == ""


async def test_refresh_error_keeps_old_cache(monkeypatch):
    """Ошибка fetch'а → прежний models_cache сохранён, пишется только models_error"""
    p = _P(provider_type="ollama", models_cache=[{"id": "old", "free": True}])
    monkeypatch.setattr(model_cache, "SessionLocal", lambda: _Ctx(_Session(p)))

    async def boom(*a, **k):
        raise RuntimeError("net down")

    monkeypatch.setattr(model_cache, "list_models", boom)
    await model_cache.refresh_provider_models(uuid.uuid4())
    assert p.models_cache == [{"id": "old", "free": True}]  # не затёрт
    assert "net down" in p.models_error


async def test_refresh_no_key_sets_error_without_network(monkeypatch):
    """Тип требует ключ, а его нет → error='нет ключа', list_models не зовётся"""
    p = _P(provider_type="groq", api_key="")
    monkeypatch.setattr(model_cache, "SessionLocal", lambda: _Ctx(_Session(p)))
    called = {"n": 0}

    async def fake_list(*a, **k):
        called["n"] += 1
        return []

    monkeypatch.setattr(model_cache, "list_models", fake_list)
    await model_cache.refresh_provider_models(uuid.uuid4())
    assert p.models_error == "нет ключа" and called["n"] == 0


async def test_get_route_returns_cache_no_network():
    """GET /llm-providers/{id}/models отдаёт кэш из БД без httpx-вызова"""
    from app.api.v1 import admin_llm

    p = _P(models_cache=[{"id": "x", "free": True}])

    class _S:
        async def get(self, _m, _pid):
            return p

    res = await admin_llm.provider_models(uuid.uuid4(), _S())
    assert res["models"] == [{"id": "x", "free": True}] and res["error"] is None
