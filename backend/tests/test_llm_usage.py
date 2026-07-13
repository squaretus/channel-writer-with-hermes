"""Учёт usage LLM-провайдеров: извлечение токенов из ответов/SSE-хвостов (pure),
fire-and-forget запись (ошибка БД глотается), выбор гранулярности таймлайна,
тела запроса/ответа при ошибках (кап, лёгкий список, деталка)."""
from datetime import datetime, timedelta, timezone

from app.services.llm_usage import (
    cap_body,
    extract_stream_usage,
    extract_usage,
    pick_bucket,
    record_usage,
)

NOW = datetime(2026, 7, 9, 12, 0, tzinfo=timezone.utc)


def test_extract_usage_openai_shape():
    """Стандартная OpenAI-форма usage → тройка токенов"""
    data = {"usage": {"prompt_tokens": 84, "completion_tokens": 128, "total_tokens": 212}}
    assert extract_usage(data) == (84, 128, 212)


def test_extract_usage_groq_fallback():
    """Groq в стриме кладёт usage в x_groq.usage — фолбэк работает"""
    data = {"x_groq": {"usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}}
    assert extract_usage(data) == (10, 5, 15)


def test_extract_usage_garbage():
    """Мусор/пустота/не-int значения → None'ы (учёт не падает)"""
    assert extract_usage({}) == (None, None, None)
    assert extract_usage({"usage": None}) == (None, None, None)
    assert extract_usage({"usage": {"prompt_tokens": "12"}}) == (None, None, None)
    assert extract_usage("не dict") == (None, None, None)  # type: ignore[arg-type]


def test_extract_stream_usage_final_frame():
    """Usage — в финальном data-кадре перед [DONE]; контентные кадры без usage пропускаются"""
    tail = (
        'data: {"choices":[{"delta":{"content":"привет"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"!"}}]}\n\n'
        'data: {"choices":[],"usage":{"prompt_tokens":7,"completion_tokens":3,"total_tokens":10}}\n\n'
        "data: [DONE]\n\n"
    )
    assert extract_stream_usage(tail) == (7, 3, 10)


def test_extract_stream_usage_no_usage_frames():
    """Провайдер не отдал usage в стриме → None'ы (запрос всё равно посчитается)"""
    tail = 'data: {"choices":[{"delta":{"content":"x"}}]}\n\ndata: [DONE]\n\n'
    assert extract_stream_usage(tail) == (None, None, None)


def test_extract_stream_usage_skips_broken_frames():
    """Обрезанный первый кадр (хвост 16КБ мог разрезать JSON) не мешает найти usage дальше"""
    tail = (
        '"content":"обрезок без data-префикса"}]}\n\n'
        "data: {битый json\n\n"
        'data: {"usage":{"prompt_tokens":1,"completion_tokens":2,"total_tokens":3}}\n\n'
    )
    assert extract_stream_usage(tail) == (1, 2, 3)


def test_extract_stream_usage_groq_final_frame():
    """Groq: usage в x_groq финального кадра"""
    tail = 'data: {"x_groq":{"usage":{"prompt_tokens":4,"completion_tokens":6,"total_tokens":10}}}\n\n'
    assert extract_stream_usage(tail) == (4, 6, 10)


def test_extract_stream_error_from_error_frame():
    """Groq умеет вернуть 200 и отдать ошибку КАДРОМ в стриме (tool validation) — ловим её текст"""
    from app.services.llm_usage import extract_stream_error

    tail = (
        'data: {"choices":[{"delta":{"content":"x"}}]}\n\n'
        'data: {"error":{"message":"tool call validation failed: attempted to call tool ...","code":400}}\n\n'
    )
    assert extract_stream_error(tail).startswith("tool call validation failed")


def test_extract_stream_error_empty_on_clean_stream():
    """Нормальный стрим (контент + usage + [DONE]) → ошибки нет"""
    from app.services.llm_usage import extract_stream_error

    tail = (
        'data: {"choices":[{"delta":{"content":"ок"}}]}\n\n'
        'data: {"usage":{"prompt_tokens":1,"completion_tokens":1,"total_tokens":2}}\n\n'
        "data: [DONE]\n\n"
    )
    assert extract_stream_error(tail) == ""
    assert extract_stream_error("") == ""


async def test_record_usage_swallows_db_errors(monkeypatch):
    """Ошибка БД при записи учёта НЕ пробрасывается — трафик важнее учёта"""
    from app import database

    class _BrokenSession:
        async def __aenter__(self):
            raise RuntimeError("БД лежит")

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(database, "SessionLocal", lambda: _BrokenSession())
    await record_usage(  # не должно кинуть
        provider_id=None, provider_label="x", model="m", source="proxy", status_code=200,
    )


async def test_record_usage_bg_survives_task_cancellation(monkeypatch):
    """Запись учёта стрима переживает отмену request-таски: уборка StreamingResponse
    отменяет таску (CancelledError мимо except Exception) — до фикса строки 200-стримов
    терялись. _record_usage_bg планирует запись отдельной таской на loop'е."""
    import asyncio

    import pytest

    from app import llm_proxy

    recorded = asyncio.Event()

    async def _fake_record(**_kw):
        recorded.set()

    monkeypatch.setattr(llm_proxy, "record_usage", _fake_record)

    async def _doomed_request():
        llm_proxy._record_usage_bg(
            provider_id=None, provider_label="x", model="m",
            source="proxy", status_code=200, streamed=True,
        )
        await asyncio.sleep(10)  # «стрим-уборка»: сюда прилетает cancel

    task = asyncio.create_task(_doomed_request())
    await asyncio.sleep(0)  # таска стартовала и запланировала запись
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.wait_for(recorded.wait(), timeout=1)  # запись всё равно выполнилась


def test_llm_usage_fk_cascades_on_provider_delete():
    """Удаление провайдера уносит его историю запросов (решение владельца 09.07.2026:
    сироты со снапшот-label выглядели дублем карточки при пересоздании провайдера)"""
    from app.models.llm_usage import LlmUsage

    fk = next(iter(LlmUsage.__table__.foreign_keys))
    assert fk.ondelete == "CASCADE"


def test_pick_bucket_short_periods_hourly():
    """Период ≤48ч → почасовые бакеты; длиннее/без границ → дневные"""
    assert pick_bucket(NOW - timedelta(hours=24), NOW) == "hour"
    assert pick_bucket(NOW - timedelta(hours=48), NOW) == "hour"
    assert pick_bucket(NOW - timedelta(days=7), NOW) == "day"
    assert pick_bucket(None, None) == "day"


def test_inject_stream_usage_only_for_stream():
    """stream_options.include_usage добавляется ТОЛЬКО stream-запросам; явно заданный клиентом
    stream_options не перетирается; не-stream тело не трогается"""
    from app.llm_proxy import _inject_stream_usage

    assert _inject_stream_usage({"stream": True})["stream_options"] == {"include_usage": True}
    custom = _inject_stream_usage({"stream": True, "stream_options": {"include_usage": False}})
    assert custom["stream_options"] == {"include_usage": False}
    assert "stream_options" not in _inject_stream_usage({"messages": []})


async def test_usage_route_validates_period_and_source():
    """Мусорные period/source → 422 до обращения к БД (session не используется)"""
    import pytest
    from fastapi import HTTPException

    from app.api.v1.admin_usage import llm_usage

    with pytest.raises(HTTPException) as e:
        await llm_usage(period="мусор", source=None, session=None)
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        await llm_usage(period=None, source=["bogus"], session=None)
    assert e.value.status_code == 422


async def test_usage_route_passes_recent_limit(monkeypatch):
    """recent_limit доходит до recent_usage (пагинация «Последних запросов»: фронт просит 200,
    границы 1..500 держит Query-валидация роута)"""
    from app.api.v1 import admin_usage

    recent_kwargs: dict = {}

    async def _empty(_session, **_kw):
        return []

    async def _recent(_session, **kw):
        recent_kwargs.update(kw)
        return []

    monkeypatch.setattr(admin_usage.usage_svc, "usage_summary", _empty)
    monkeypatch.setattr(admin_usage.usage_svc, "usage_timeline", _empty)
    monkeypatch.setattr(admin_usage.usage_svc, "recent_usage", _recent)

    await admin_usage.llm_usage(period=None, source=None, recent_limit=200, session=None)
    assert recent_kwargs["limit"] == 200


# --- Тела запроса/ответа при ошибках (деталка на /usage) ---


def test_cap_body_caps_with_marker():
    """Тело до капа проходит целиком; сверх капа — режется с явным маркером усечения"""
    from app.services.llm_usage import _BODY_CAP

    assert cap_body("") == ""
    assert cap_body(None) == ""
    assert cap_body("короткое") == "короткое"
    capped = cap_body("x" * (_BODY_CAP + 1000))
    assert len(capped) == _BODY_CAP
    assert capped.endswith("…[обрезано]")


async def test_recent_usage_excludes_bodies():
    """Список «Последних запросов» НЕ тянет тела (по 200КБ на строку) — только флаг has_bodies"""
    from app.services.llm_usage import recent_usage

    captured = {}

    class _Res:
        def all(self):
            return []

    class _FakeSession:
        async def execute(self, q):
            captured["cols"] = [c.key for c in q.selected_columns]
            return _Res()

    await recent_usage(_FakeSession(), start=None, end=None, sources=["proxy"])
    assert "has_bodies" in captured["cols"]
    assert "request_body" not in captured["cols"]
    assert "response_body" not in captured["cols"]


async def test_usage_detail_route_404(monkeypatch):
    """Деталка по несуществующему id → 404 (для NotFoundDialog при битом URL)"""
    import uuid as _uuid

    import pytest
    from fastapi import HTTPException

    from app.api.v1 import admin_usage

    async def _none(_session, _id):
        return None

    monkeypatch.setattr(admin_usage.usage_svc, "usage_detail", _none)
    with pytest.raises(HTTPException) as e:
        await admin_usage.llm_usage_detail(_uuid.uuid4(), session=None)
    assert e.value.status_code == 404


# --- Прокси пишет тела ТОЛЬКО в ошибочных ветках ---

import types  # noqa: E402


def _proxy_provider():
    import uuid as _uuid

    return types.SimpleNamespace(
        id=_uuid.uuid4(), label="p", model="m", base_url="http://x/v1", api_key="k",
        provider_type="openai_compat", reasoning_effort="off", max_tokens=None, extra_params={},
    )


class _ProxyResp:
    def __init__(self, status_code, chunks=None, body=b"", headers=None):
        self.status_code = status_code
        self.headers = headers or {}
        self._chunks = chunks or []
        self._body = body

    async def aiter_bytes(self):
        for c in self._chunks:
            yield c

    async def aread(self):
        return self._body

    async def aclose(self):
        return None


class _FakeProxyClient:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc = resp, exc

    def build_request(self, method, url, json=None, headers=None):
        return ("req", url, json)

    async def send(self, req, stream=True):
        if self.exc:
            raise self.exc
        return self.resp


def _patch_proxy(monkeypatch, prov, client):
    from app import llm_proxy

    recorded: dict = {}

    async def _cands():
        return [prov]

    async def _noop_status(*_a, **_k):
        return None

    async def _rec(**kw):
        recorded.update(kw)

    async def _noop_guard(_url):
        return None

    monkeypatch.setattr(llm_proxy, "_ordered_candidates", _cands)
    monkeypatch.setattr(llm_proxy, "_update_status", _noop_status)
    monkeypatch.setattr(llm_proxy, "record_usage", _rec)
    monkeypatch.setattr(llm_proxy, "assert_public_url_async", _noop_guard)
    monkeypatch.setattr(llm_proxy, "_client", client)
    return recorded


async def test_proxy_non200_records_bodies(monkeypatch):
    """Не-200 от провайдера → в учёте тело запроса (как ушёл) и тело ответа (ошибка)"""
    from app import llm_proxy

    client = _FakeProxyClient(resp=_ProxyResp(429, body=b'{"error":"rate limit"}'))
    recorded = _patch_proxy(monkeypatch, _proxy_provider(), client)
    out = await llm_proxy.proxy_chat({"messages": [{"role": "user", "content": "hi"}]})
    assert out.status_code == 502  # единственный кандидат упал
    assert '"messages"' in recorded["request_body"]
    assert recorded["response_body"] == '{"error":"rate limit"}'


async def test_proxy_network_error_records_request_body(monkeypatch):
    """Сетевая ошибка → тело запроса есть (что пытались отправить), ответа нет"""
    from app import llm_proxy

    client = _FakeProxyClient(exc=RuntimeError("connection refused"))
    recorded = _patch_proxy(monkeypatch, _proxy_provider(), client)
    await llm_proxy.proxy_chat({"messages": [{"role": "user", "content": "hi"}]})
    assert '"messages"' in recorded["request_body"]
    assert recorded.get("response_body", "") == ""


async def test_proxy_stream_error_records_bodies(monkeypatch):
    """Ошибка КАДРОМ в 200-стриме → тела пишутся: запрос + хвост потока с кадром ошибки"""
    from app import llm_proxy

    chunks = [
        b'data: {"choices":[{"delta":{"content":"x"}}]}\n\n',
        b'data: {"error":{"message":"boom"}}\n\n',
    ]
    client = _FakeProxyClient(
        resp=_ProxyResp(200, chunks=chunks, headers={"content-type": "text/event-stream"})
    )
    recorded = _patch_proxy(monkeypatch, _proxy_provider(), client)
    out = await llm_proxy.proxy_chat({"stream": True, "messages": [{"role": "user", "content": "hi"}]})
    async for _ in out.body_iterator:  # доедаем стрим → finally пишет учёт фоновой таской
        pass
    import asyncio

    for _ in range(50):  # ждём фоновую запись
        if recorded:
            break
        await asyncio.sleep(0.01)
    assert recorded["error_detail"] == "boom"
    assert '"stream": true' in recorded["request_body"]
    assert '"boom"' in recorded["response_body"]


async def test_proxy_clean_stream_no_bodies(monkeypatch):
    """Чистый 200-стрим (usage-кадр, без ошибок) → тела НЕ пишутся (решение владельца)"""
    from app import llm_proxy

    chunks = [
        b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n',
        b'data: {"usage":{"prompt_tokens":1,"completion_tokens":1,"total_tokens":2}}\n\n',
        b"data: [DONE]\n\n",
    ]
    client = _FakeProxyClient(
        resp=_ProxyResp(200, chunks=chunks, headers={"content-type": "text/event-stream"})
    )
    recorded = _patch_proxy(monkeypatch, _proxy_provider(), client)
    out = await llm_proxy.proxy_chat({"stream": True, "messages": [{"role": "user", "content": "hi"}]})
    async for _ in out.body_iterator:
        pass
    import asyncio

    for _ in range(50):
        if recorded:
            break
        await asyncio.sleep(0.01)
    assert recorded["total_tokens"] == 2
    assert recorded["request_body"] == ""
    assert recorded["response_body"] == ""
