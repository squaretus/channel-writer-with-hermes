"""Фоновый quota-монитор: периодически опрашивает включённых LLM-провайдеров минимальным запросом,
разбирает ответ (services/quota.py) и пишет статус/остаток/кулдаун в llm_providers. Роутинг
(build_agent_config) на основе этого ставит primary = первый ДОСТУПНЫЙ провайдер.

Экономия квоты: провайдера в активном кулдауне НЕ опрашиваем (и так знаем — лимит); можно выключить
опрос конкретного провайдера (monitor_enabled=false) — важно для тарифов с крошечным дневным лимитом.
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ..database import SessionLocal
from ..models.llm_provider import LlmProvider
from .llm_adapt import adapt_request
from .llm_usage import extract_usage, record_usage
from .net_guard import assert_public_url_async
from .provider_types import (
    auth_headers,
    needs_key,
    provider_endpoint,
    provider_headers,
    token_param,
)
from .quota import apply_probe_status, parse_chat_content, parse_probe


async def _guard_base_url(provider: LlmProvider) -> None:
    if provider.provider_type == "openai_compat":
        await assert_public_url_async(provider.base_url)


async def probe_provider(client: httpx.AsyncClient, provider: LlmProvider, now: datetime) -> dict:
    """Минимальный chat-запрос к провайдеру → разбор в статус. Сетевая ошибка → error."""
    url = provider_endpoint(provider, "/chat/completions")
    payload = {
        "model": provider.model,
        "messages": [{"role": "user", "content": "ping"}],
        token_param(provider.provider_type): 1,
    }
    headers = provider_headers(provider)
    try:
        await _guard_base_url(provider)
        r = await client.post(url, json=payload, headers=headers, timeout=20)
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "status_detail": f"нет связи: {e}"[:200],
                "cooldown_until": None, "remaining_requests": None, "remaining_tokens": None,
                "_bodies": (json.dumps(payload, ensure_ascii=False), "")}
    lc_headers = {k.lower(): v for k, v in r.headers.items()}
    res = parse_probe(r.status_code, lc_headers, r.text, now)
    try:
        res["_usage"] = (r.status_code, extract_usage(r.json()))
    except Exception:  # noqa: BLE001
        res["_usage"] = (r.status_code, (None, None, None))
    if r.status_code != 200:
        res["_bodies"] = (json.dumps(payload, ensure_ascii=False), r.text)
    return res


_TEST_PROMPT = "Ответь одним коротким предложением: какая ты модель?"
_TEST_MAX_TOKENS = 1024


async def _run_test(
    client: httpx.AsyncClient, provider: LlmProvider, now: datetime, *,
    path: str, build_body, parse_ok, error_extra: dict | None = None,
) -> tuple[dict, dict]:
    """Общий каркас живого теста провайдера (chat/embedding): build_body → guard → post →
    parse_probe → на ошибке служебный `_bodies`+probe_res; на успехе — parse_ok(response, latency).
    Различия chat/embedding — в аргументах path/build_body/parse_ok/error_extra."""
    extra = error_extra or {}
    body = build_body()
    url = provider_endpoint(provider, path)
    headers = provider_headers(provider)
    t0 = time.monotonic()
    try:
        await _guard_base_url(provider)
        r = await client.post(url, json=body, headers=headers, timeout=30)
    except Exception as e:  # noqa: BLE001
        latency = int((time.monotonic() - t0) * 1000)
        detail = f"нет связи: {e}"
        probe_res = {"status": "error", "status_detail": detail[:200],
                     "cooldown_until": None, "remaining_requests": None, "remaining_tokens": None}
        return {**extra, "ok": False, "error": detail[:300], "latency_ms": latency, "status_code": 0,
                "_bodies": (json.dumps(body, ensure_ascii=False), "")}, probe_res
    latency = int((time.monotonic() - t0) * 1000)
    lc_headers = {k.lower(): v for k, v in r.headers.items()}
    probe_res = parse_probe(r.status_code, lc_headers, r.text, now)
    if r.status_code != 200:
        return {**extra, "ok": False, "error": probe_res["status_detail"], "latency_ms": latency,
                "status_code": r.status_code,
                "_bodies": (json.dumps(body, ensure_ascii=False), r.text)}, probe_res
    return parse_ok(r, latency), probe_res


def _parse_chat_ok(r, latency: int) -> dict:
    try:
        data = r.json()
        content = parse_chat_content(data)
        tokens = extract_usage(data)
    except Exception:  # noqa: BLE001 — невалидный JSON от провайдера
        content, tokens = "", (None, None, None)
    return {"ok": True, "kind": "chat", "content": content, "latency_ms": latency,
            "status_code": 200, "usage_tokens": tokens}


async def run_provider_test(
    client: httpx.AsyncClient, provider: LlmProvider, now: datetime
) -> tuple[dict, dict | None]:
    """Живой мини-чат НАПРЯМУЮ провайдеру (кнопка «Тест» в админке): реальный ответ модели + latency.
    НЕ через proxy_chat — тестируем именно этого провайдера, без failover-цепочки. Запрос собирает
    adapt_request (правильная форма model/reasoning под провайдера).
    Возвращает (результат для UI: {ok, content|error, latency_ms}, probe_res для apply_probe_status)."""
    def build_body():
        return adapt_request(
            {"messages": [{"role": "user", "content": _TEST_PROMPT}], "max_tokens": _TEST_MAX_TOKENS},
            model=provider.model,
            max_tokens=provider.max_tokens,
            provider_type=provider.provider_type,
            reasoning_effort=provider.reasoning_effort,
            extra_params=provider.extra_params,
        )

    return await _run_test(client, provider, now, path="/chat/completions",
                           build_body=build_body, parse_ok=_parse_chat_ok)


_EMBED_TEST_INPUT = "Проверка связи: получить эмбеддинг этой строки."


def _parse_embedding_ok(r, latency: int) -> dict:
    try:
        data = r.json()
        vec = ((data.get("data") or [{}])[0]).get("embedding") or []
        tokens = extract_usage(data)
    except Exception:  # noqa: BLE001 — невалидный JSON от провайдера
        vec, tokens = [], (None, None, None)
    dims = len(vec)
    preview = [round(float(x), 5) for x in vec[:8]]
    content = f"Вектор из {dims} чисел" if dims else "пустой вектор"
    return {"ok": dims > 0, "kind": "embedding", "content": content, "embedding_dims": dims,
            "embedding_preview": preview, "latency_ms": latency, "status_code": 200,
            "usage_tokens": tokens,
            **({} if dims else {"error": "провайдер вернул пустой вектор"})}


async def run_embedding_test(
    client: httpx.AsyncClient, provider: LlmProvider, now: datetime
) -> tuple[dict, dict | None]:
    """Живой тест эмбеддинг-провайдера (та же кнопка «Проверить»): POST /embeddings со строкой →
    вектор (размерность + превью первых компонент) + latency, попутно quota-статус (parse_probe).
    Возвращает (результат для UI, probe_res для apply_probe_status)."""
    from .embeddings import build_embedding_body

    def build_body():
        return build_embedding_body(provider, _EMBED_TEST_INPUT)

    return await _run_test(client, provider, now, path="/embeddings",
                           build_body=build_body, parse_ok=_parse_embedding_ok,
                           error_extra={"kind": "embedding"})


_STT_SAMPLE = Path(__file__).parent / "assets" / "stt_sample.m4a"


async def run_speech_test(
    client: httpx.AsyncClient, provider: LlmProvider, now: datetime
) -> tuple[dict, dict | None]:
    """Живой тест speech-провайдера (кнопка «Проверить»): встроенный аудио-сэмпл → POST
    /audio/transcriptions → распознанный текст + latency, попутно quota-статус (parse_probe).
    Своя multipart-логика — `_run_test` json-only. Возвращает (результат для UI, probe_res)."""
    from .transcription import build_transcription_data

    audio = _STT_SAMPLE.read_bytes()
    url = provider_endpoint(provider, "/audio/transcriptions")
    data = build_transcription_data(provider)
    files = {"file": ("stt_sample.m4a", audio, "audio/mp4")}
    headers = auth_headers(provider.api_key)  # multipart Content-Type ставит httpx
    t0 = time.monotonic()
    try:
        await _guard_base_url(provider)
        r = await client.post(url, files=files, data=data, headers=headers, timeout=60)
    except Exception as e:  # noqa: BLE001
        latency = int((time.monotonic() - t0) * 1000)
        detail = f"нет связи: {e}"
        probe_res = {"status": "error", "status_detail": detail[:200],
                     "cooldown_until": None, "remaining_requests": None, "remaining_tokens": None}
        return {"kind": "speech", "ok": False, "error": detail[:300], "latency_ms": latency,
                "status_code": 0, "_bodies": (json.dumps(data, ensure_ascii=False), "")}, probe_res
    latency = int((time.monotonic() - t0) * 1000)
    lc_headers = {k.lower(): v for k, v in r.headers.items()}
    probe_res = parse_probe(r.status_code, lc_headers, r.text, now)
    if r.status_code != 200:
        return {"kind": "speech", "ok": False, "error": probe_res["status_detail"],
                "latency_ms": latency, "status_code": r.status_code,
                "_bodies": (json.dumps(data, ensure_ascii=False), r.text)}, probe_res
    try:
        text = (r.json() or {}).get("text", "")
    except Exception:  # noqa: BLE001 — невалидный JSON от провайдера
        text = ""
    return {"ok": bool(text), "kind": "speech", "content": text, "latency_ms": latency,
            "status_code": 200, "usage_tokens": (None, None, None),
            **({} if text else {"error": "провайдер вернул пустой текст"})}, probe_res


async def test_provider(provider_id) -> dict:
    """Обёртка с I/O для POST /admin/llm-providers/{id}/test: ЕДИНЫЙ «Проверить» — живой запрос
    провайдеру (chat → вопрос модели, embedding → вектор строки) + попутное обновление quota-статуса
    (заменяет отдельную кнопку проверки лимита)."""
    async with SessionLocal() as session:
        p = await session.get(LlmProvider, provider_id)
    if p is None:
        return {"ok": False, "error": "провайдер не найден"}
    if needs_key(p.provider_type) and not p.api_key:
        return {"ok": False, "error": "нет ключа"}
    now = datetime.now(timezone.utc)
    category = p.category or "chat"
    async with httpx.AsyncClient() as client:
        if category == "embedding":
            result, probe_res = await run_embedding_test(client, p, now)
        elif category == "speech":
            result, probe_res = await run_speech_test(client, p, now)
        else:
            result, probe_res = await run_provider_test(client, p, now)
    if probe_res is not None:
        await apply_probe_status(provider_id, probe_res, now)
    pt, ct, tt = result.pop("usage_tokens", (None, None, None))
    req_body, resp_body = result.pop("_bodies", ("", ""))
    await record_usage(
        provider_id=p.id, provider_label=p.label, model=p.model, source="test",
        status_code=result.pop("status_code", 0), latency_ms=result.get("latency_ms"),
        prompt_tokens=pt, completion_tokens=ct, total_tokens=tt,
        error_detail=result.get("error") or "",
        request_body=req_body, response_body=resp_body,
    )
    return result


async def check_provider(provider_id) -> None:
    """Разовая проверка КОНКРЕТНОГО провайдера его ТЕКУЩЕЙ моделью (после смены модели / по кнопке).
    Лёгкий запрос max_tokens=1 → статус/остаток именно этой модели."""
    async with SessionLocal() as session:
        p = await session.get(LlmProvider, provider_id)
    if p is None or (needs_key(p.provider_type) and not p.api_key):
        return
    now = datetime.now(timezone.utc)
    async with httpx.AsyncClient() as client:
        res = await probe_provider(client, p, now)
    status_code, (pt, ct, tt) = res.pop("_usage", (0, (None, None, None)))
    req_body, resp_body = res.pop("_bodies", ("", ""))
    await apply_probe_status(provider_id, res, now)
    await record_usage(
        provider_id=p.id, provider_label=p.label, model=p.model, source="probe",
        status_code=status_code, prompt_tokens=pt, completion_tokens=ct, total_tokens=tt,
        error_detail=("" if status_code == 200 else (res.get("status_detail") or "")),
        request_body=req_body, response_body=resp_body,
    )
    print(f"[quota] check {p.label} ({p.model}): {res['status']} {res['status_detail']}")


_check_tasks: set[asyncio.Task] = set()


async def _check_bg(provider_id) -> None:
    try:
        await check_provider(provider_id)
    except Exception:  # noqa: BLE001 — проба best-effort, не влияет на ответ PATCH
        pass


def schedule_provider_check(provider_id) -> None:
    """Fire-and-forget проба лимита после смены модели: живой запрос (до ~20с) уходит в фон,
    PATCH отвечает сразу, не блокируя request lifecycle."""
    t = asyncio.get_running_loop().create_task(_check_bg(provider_id))
    _check_tasks.add(t)
    t.add_done_callback(_check_tasks.discard)
