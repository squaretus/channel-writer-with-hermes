"""Живой тест LLM-провайдера (run_provider_test): ответ модели + latency + probe-статус.
Граница httpx — фейковый клиент, записывающий запрос."""
import types
from datetime import datetime, timezone

from app.quota_monitor import run_provider_test

NOW = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)


def _provider(**over):
    base = dict(
        base_url="https://api.groq.com/openai/v1", model="llama-3.3-70b",
        api_key="k", reasoning_effort="off", max_tokens=None,
        provider_type="groq", extra_params={},
    )
    base.update(over)
    return types.SimpleNamespace(**base)


class _FakeResp:
    def __init__(self, status_code, headers=None, text="", json_data=None):
        self.status_code = status_code
        self.headers = headers or {}
        self.text = text
        self._json = json_data

    def json(self):
        if self._json is None:
            raise ValueError("не JSON")
        return self._json


class _FakeClient:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.calls = resp, exc, []

    async def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        if self.exc:
            raise self.exc
        return self.resp


async def test_provider_test_success_returns_content_and_latency():
    """200 → ok, текст ответа модели, latency_ms; probe_res=ok; в payload — model провайдера и
    кап ≤1024 ключом типа (groq → max_completion_tokens, max_tokens уходить НЕ должен)"""
    resp = _FakeResp(200, headers={"x-ratelimit-remaining-requests": "99"},
                     json_data={"choices": [{"message": {"content": "Я llama."}}]})
    client = _FakeClient(resp=resp)
    result, probe = await run_provider_test(client, _provider(), NOW)
    assert result["ok"] is True and result["content"] == "Я llama."
    assert isinstance(result["latency_ms"], int) and result["latency_ms"] >= 0
    assert probe["status"] == "ok"
    call = client.calls[0]
    assert call["url"].endswith("/chat/completions")
    assert call["json"]["model"] == "llama-3.3-70b"
    assert 0 < call["json"]["max_completion_tokens"] <= 1024
    assert "max_tokens" not in call["json"]
    assert call["headers"]["Authorization"] == "Bearer k"


async def test_provider_test_ollama_without_key_and_max_tokens():
    """Ollama: ключ не нужен — Authorization не шлём; кап остаётся обычным max_tokens"""
    resp = _FakeResp(200, json_data={"choices": [{"message": {"content": "Я qwen."}}]})
    client = _FakeClient(resp=resp)
    result, _ = await run_provider_test(
        client, _provider(provider_type="ollama", base_url="http://host.docker.internal:11434/v1",
                          api_key=""), NOW,
    )
    assert result["ok"] is True
    call = client.calls[0]
    assert "Authorization" not in call["headers"]
    assert 0 < call["json"]["max_tokens"] <= 1024


async def test_embedding_test_returns_vector():
    """embedding: 200 → ok, размерность+превью вектора, latency; запрос уходит на /embeddings со строкой,
    попутно quota-статус (та же кнопка «Проверить», что и у чата)"""
    from app.quota_monitor import _EMBED_TEST_INPUT, run_embedding_test

    resp = _FakeResp(200, headers={"x-ratelimit-remaining-requests": "9"},
                     json_data={"data": [{"embedding": [0.1, -0.2, 0.3, 0.4]}],
                                "usage": {"prompt_tokens": 5, "total_tokens": 5}})
    client = _FakeClient(resp=resp)
    result, probe = await run_embedding_test(client, _provider(model="text-embedding-004"), NOW)
    assert result["ok"] is True and result["kind"] == "embedding"
    assert result["embedding_dims"] == 4 and result["embedding_preview"] == [0.1, -0.2, 0.3, 0.4]
    assert isinstance(result["latency_ms"], int) and probe["status"] == "ok"
    call = client.calls[0]
    assert call["url"].endswith("/embeddings")
    assert call["json"] == {"model": "text-embedding-004", "input": _EMBED_TEST_INPUT}


async def test_embedding_test_empty_vector_is_not_ok():
    """embedding: пустой вектор от провайдера → ok=False с пояснением"""
    from app.quota_monitor import run_embedding_test

    client = _FakeClient(resp=_FakeResp(200, json_data={"data": []}))
    result, _ = await run_embedding_test(client, _provider(), NOW)
    assert result["ok"] is False and "пустой вектор" in result["error"]


async def test_provider_test_rate_limited():
    """429 + retry-after → ok=False, error про rate limit, probe_res=limited (кулдаун запишется)"""
    client = _FakeClient(resp=_FakeResp(429, headers={"retry-after": "30"}))
    result, probe = await run_provider_test(client, _provider(), NOW)
    assert result["ok"] is False and "rate limit" in result["error"]
    assert probe["status"] == "limited"


async def test_provider_test_network_error():
    """Сеть упала → ok=False «нет связи», probe_res=error (статус провайдера обновится честно)"""
    client = _FakeClient(exc=RuntimeError("connection refused"))
    result, probe = await run_provider_test(client, _provider(), NOW)
    assert result["ok"] is False and result["error"].startswith("нет связи")
    assert probe["status"] == "error"


async def test_provider_test_caps_max_tokens_by_provider_limit():
    """У провайдера свой max_tokens меньше теста → кап действует (adapt_request, ключ типа)"""
    client = _FakeClient(resp=_FakeResp(200, json_data={"choices": [{"message": {"content": "ок"}}]}))
    await run_provider_test(client, _provider(max_tokens=64), NOW)
    assert client.calls[0]["json"]["max_completion_tokens"] == 64


async def test_provider_test_error_carries_bodies():
    """Не-200 у теста → служебный _bodies (запрос + ответ) для записи в учёт; 200 — без тел"""
    client = _FakeClient(resp=_FakeResp(401, text='{"error":"bad key"}'))
    result, _ = await run_provider_test(client, _provider(), NOW)
    req_body, resp_body = result["_bodies"]
    assert '"messages"' in req_body and resp_body == '{"error":"bad key"}'

    ok_client = _FakeClient(resp=_FakeResp(200, json_data={"choices": [{"message": {"content": "ок"}}]}))
    ok_result, _ = await run_provider_test(ok_client, _provider(), NOW)
    assert "_bodies" not in ok_result


async def test_probe_provider_error_carries_bodies():
    """Не-200 у quota-пробы → _bodies (payload + ответ); 200 — без тел; сеть упала — только запрос"""
    from app.quota_monitor import probe_provider

    client = _FakeClient(resp=_FakeResp(429, headers={"retry-after": "30"}, text="limited"))
    res = await probe_provider(client, _provider(), NOW)
    req_body, resp_body = res["_bodies"]
    assert '"model"' in req_body and resp_body == "limited"

    ok = await probe_provider(
        _FakeClient(resp=_FakeResp(200, json_data={"choices": []})), _provider(), NOW
    )
    assert "_bodies" not in ok

    down = await probe_provider(_FakeClient(exc=RuntimeError("boom")), _provider(), NOW)
    assert down["_bodies"][0] and down["_bodies"][1] == ""


# --- PATCH провайдера: смена модели триггерит проверку лимита НА СЕРВЕРЕ (раньше это делал фронт
# составной операцией update → check) ---

def _db_provider():
    import uuid as _uuid

    from app.models.llm_provider import LlmProvider

    p = LlmProvider(
        label="x", provider_type="openai_compat", base_url="http://u/v1", model="m", api_key="k",
        max_tokens=None, position=0, enabled=True, extra_params={},
        status="ok", status_detail="", reasoning_effort="off", monitor_enabled=True,
    )
    p.id = _uuid.uuid4()
    p.created_at = NOW
    return p


class _RouteSession:
    async def refresh(self, obj):
        return None


async def test_patch_model_triggers_server_side_check(monkeypatch):
    """PATCH {model} → сервер планирует ФОНОВУЮ пробу check_provider (best-effort, не блокирует ответ)"""
    import asyncio

    import app.quota_monitor as qm
    from app.api.v1 import admin_llm
    from app.schemas.llm_provider import LlmProviderUpdate

    p = _db_provider()
    checks = []

    async def fake_update(_s, _pid, _body):
        return p

    async def fake_check(pid):
        checks.append(pid)

    monkeypatch.setattr(admin_llm.svc, "update_provider", fake_update)
    monkeypatch.setattr(qm, "check_provider", fake_check)

    await admin_llm.update_provider(p.id, LlmProviderUpdate(model="m2"), _RouteSession())
    await asyncio.gather(*list(qm._check_tasks))  # дождаться фоновой пробы
    assert checks == [p.id]

    await admin_llm.update_provider(p.id, LlmProviderUpdate(label="без модели"), _RouteSession())
    await asyncio.gather(*list(qm._check_tasks))
    assert checks == [p.id]  # без model — проверка не планируется


async def test_patch_model_check_failure_is_swallowed(monkeypatch):
    """Упавшая фоновая проба не ломает PATCH — ошибка глотается, ответ отдаётся сразу"""
    import asyncio

    import app.quota_monitor as qm
    from app.api.v1 import admin_llm
    from app.schemas.llm_provider import LlmProviderUpdate

    p = _db_provider()

    async def fake_update(_s, _pid, _body):
        return p

    async def fake_check(_pid):
        raise RuntimeError("сеть упала")

    monkeypatch.setattr(admin_llm.svc, "update_provider", fake_update)
    monkeypatch.setattr(qm, "check_provider", fake_check)

    out = await admin_llm.update_provider(p.id, LlmProviderUpdate(model="m2"), _RouteSession())
    assert out.model == "m"  # ответ собран сразу, до пробы
    await asyncio.gather(*list(qm._check_tasks))  # фоновая проба падает, но исключение проглочено
