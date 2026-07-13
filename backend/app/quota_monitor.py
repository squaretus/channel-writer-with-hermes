"""Фоновый quota-монитор: периодически опрашивает включённых LLM-провайдеров минимальным запросом,
разбирает ответ (services/quota.py) и пишет статус/остаток/кулдаун в llm_providers. Роутинг
(build_agent_config) на основе этого ставит primary = первый ДОСТУПНЫЙ провайдер.

Экономия квоты: провайдера в активном кулдауне НЕ опрашиваем (и так знаем — лимит); можно выключить
опрос конкретного провайдера (monitor_enabled=false) — важно для тарифов с крошечным дневным лимитом.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import httpx

from .database import SessionLocal
from .models.llm_provider import LlmProvider
from .services.llm_adapt import adapt_request
from .services.llm_usage import extract_usage, record_usage
from .services.net_guard import assert_public_url_async
from .services.provider_types import auth_headers, needs_key, token_param
from .services.quota import parse_chat_content, parse_probe


async def _guard_base_url(provider: LlmProvider) -> None:
    if provider.provider_type == "openai_compat":
        await assert_public_url_async(provider.base_url)


async def probe_provider(client: httpx.AsyncClient, provider: LlmProvider, now: datetime) -> dict:
    """Минимальный chat-запрос к провайдеру → разбор в статус. Сетевая ошибка → error."""
    url = provider.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": provider.model,
        "messages": [{"role": "user", "content": "ping"}],
        # Ключ капа — по типу провайдера: opencode/groq на `max_tokens` падают/deprecated.
        token_param(provider.provider_type): 1,
    }
    headers = {**auth_headers(provider.api_key), "Content-Type": "application/json"}
    try:
        await _guard_base_url(provider)
        r = await client.post(url, json=payload, headers=headers, timeout=20)
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "status_detail": f"нет связи: {e}"[:200],
                "cooldown_until": None, "remaining_requests": None, "remaining_tokens": None,
                "_bodies": (json.dumps(payload, ensure_ascii=False), "")}
    lc_headers = {k.lower(): v for k, v in r.headers.items()}
    res = parse_probe(r.status_code, lc_headers, r.text, now)
    # Служебный ключ для учёта (probe жжёт копейки, но запросы должны быть видны): usage из тела.
    try:
        res["_usage"] = (r.status_code, extract_usage(r.json()))
    except Exception:  # noqa: BLE001
        res["_usage"] = (r.status_code, (None, None, None))
    if r.status_code != 200:  # тела для деталки на /usage — только при ошибке
        res["_bodies"] = (json.dumps(payload, ensure_ascii=False), r.text)
    return res


async def _write_status(provider_id, res: dict, now: datetime) -> None:
    async with SessionLocal() as session:
        obj = await session.get(LlmProvider, provider_id)
        if obj is None:
            return
        obj.status = res["status"]
        obj.status_detail = res["status_detail"]
        obj.cooldown_until = res["cooldown_until"]
        obj.remaining_requests = res["remaining_requests"]
        obj.remaining_tokens = res["remaining_tokens"]
        obj.limit_requests = res.get("limit_requests")
        obj.limit_tokens = res.get("limit_tokens")
        obj.checked_at = now
        await session.commit()


_TEST_PROMPT = "Ответь одним коротким предложением: какая ты модель?"
# 1024, а не 1-128: reasoning-модель сначала «думает» в reasoning_content и только потом пишет ответ —
# deepseek-v4-flash-free (OpenCode Zen) на 128 и даже 512 токенах возвращал ПУСТОЙ content
# (finish_reason=length), на 1024 успевает ответить. Если всё же не успел — parse_chat_content
# показывает reasoning с пометкой.
_TEST_MAX_TOKENS = 1024


async def run_provider_test(
    client: httpx.AsyncClient, provider: LlmProvider, now: datetime
) -> tuple[dict, dict | None]:
    """Живой мини-чат НАПРЯМУЮ провайдеру (кнопка «Тест» в админке): реальный ответ модели + latency.
    НЕ через proxy_chat — тестируем именно этого провайдера, без failover-цепочки. Запрос собирает
    adapt_request (правильная форма model/reasoning под провайдера).
    Возвращает (результат для UI: {ok, content|error, latency_ms}, probe_res для _write_status)."""
    body = adapt_request(
        {"messages": [{"role": "user", "content": _TEST_PROMPT}], "max_tokens": _TEST_MAX_TOKENS},
        model=provider.model,
        max_tokens=provider.max_tokens,
        provider_type=provider.provider_type,
        reasoning_effort=provider.reasoning_effort,
        extra_params=provider.extra_params,
    )
    url = provider.base_url.rstrip("/") + "/chat/completions"
    headers = {**auth_headers(provider.api_key), "Content-Type": "application/json"}
    t0 = time.monotonic()
    try:
        await _guard_base_url(provider)
        r = await client.post(url, json=body, headers=headers, timeout=30)
    except Exception as e:  # noqa: BLE001
        latency = int((time.monotonic() - t0) * 1000)
        detail = f"нет связи: {e}"
        probe_res = {"status": "error", "status_detail": detail[:200],
                     "cooldown_until": None, "remaining_requests": None, "remaining_tokens": None}
        return {"ok": False, "error": detail[:300], "latency_ms": latency, "status_code": 0,
                "_bodies": (json.dumps(body, ensure_ascii=False), "")}, probe_res
    latency = int((time.monotonic() - t0) * 1000)
    lc_headers = {k.lower(): v for k, v in r.headers.items()}
    probe_res = parse_probe(r.status_code, lc_headers, r.text, now)
    if r.status_code != 200:
        return {"ok": False, "error": probe_res["status_detail"], "latency_ms": latency,
                "status_code": r.status_code,
                "_bodies": (json.dumps(body, ensure_ascii=False), r.text)}, probe_res
    try:
        data = r.json()
        content = parse_chat_content(data)
        tokens = extract_usage(data)
    except Exception:  # noqa: BLE001 — невалидный JSON от провайдера
        content, tokens = "", (None, None, None)
    return {"ok": True, "kind": "chat", "content": content, "latency_ms": latency,
            "status_code": 200, "usage_tokens": tokens}, probe_res


# Эмбеддинг-тест: шлём строку в /embeddings и показываем реальный вектор (размерность + первые компоненты).
_EMBED_TEST_INPUT = "Проверка связи: получить эмбеддинг этой строки."


async def run_embedding_test(
    client: httpx.AsyncClient, provider: LlmProvider, now: datetime
) -> tuple[dict, dict | None]:
    """Живой тест эмбеддинг-провайдера (та же кнопка «Проверить»): POST /embeddings со строкой →
    вектор (размерность + превью первых компонент) + latency, попутно quota-статус (parse_probe).
    Возвращает (результат для UI, probe_res для _write_status)."""
    from .services.embeddings import build_embedding_body

    url = provider.base_url.rstrip("/") + "/embeddings"
    body = build_embedding_body(provider, _EMBED_TEST_INPUT)  # + extra_params (encoding_format и т.п.)
    headers = {**auth_headers(provider.api_key), "Content-Type": "application/json"}
    t0 = time.monotonic()
    try:
        await _guard_base_url(provider)
        r = await client.post(url, json=body, headers=headers, timeout=30)
    except Exception as e:  # noqa: BLE001
        latency = int((time.monotonic() - t0) * 1000)
        detail = f"нет связи: {e}"
        probe_res = {"status": "error", "status_detail": detail[:200],
                     "cooldown_until": None, "remaining_requests": None, "remaining_tokens": None}
        return {"ok": False, "kind": "embedding", "error": detail[:300], "latency_ms": latency,
                "status_code": 0, "_bodies": (json.dumps(body, ensure_ascii=False), "")}, probe_res
    latency = int((time.monotonic() - t0) * 1000)
    lc_headers = {k.lower(): v for k, v in r.headers.items()}
    probe_res = parse_probe(r.status_code, lc_headers, r.text, now)
    if r.status_code != 200:
        return {"ok": False, "kind": "embedding", "error": probe_res["status_detail"],
                "latency_ms": latency, "status_code": r.status_code,
                "_bodies": (json.dumps(body, ensure_ascii=False), r.text)}, probe_res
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
            **({} if dims else {"error": "провайдер вернул пустой вектор"})}, probe_res


async def test_provider(provider_id) -> dict:
    """Обёртка с I/O для POST /admin/llm-providers/{id}/test: ЕДИНЫЙ «Проверить» — живой запрос
    провайдеру (chat → вопрос модели, embedding → вектор строки) + попутное обновление quota-статуса
    (заменяет отдельную кнопку проверки лимита)."""
    async with SessionLocal() as session:
        p = await session.get(LlmProvider, provider_id)
    if p is None:
        return {"ok": False, "error": "провайдер не найден"}
    if needs_key(p.provider_type) and not p.api_key:  # Ollama тестируется без ключа
        return {"ok": False, "error": "нет ключа"}
    now = datetime.now(timezone.utc)
    is_embedding = (p.category or "chat") == "embedding"
    async with httpx.AsyncClient() as client:
        if is_embedding:
            result, probe_res = await run_embedding_test(client, p, now)
        else:
            result, probe_res = await run_provider_test(client, p, now)
    if probe_res is not None:
        await _write_status(provider_id, probe_res, now)
    # Учёт: кнопка «Тест» — source=test (служебные ключи из result наружу не отдаём).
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
    await _write_status(provider_id, res, now)
    await record_usage(  # учёт: quota-проба — source=probe
        provider_id=p.id, provider_label=p.label, model=p.model, source="probe",
        status_code=status_code, prompt_tokens=pt, completion_tokens=ct, total_tokens=tt,
        error_detail=("" if status_code == 200 else (res.get("status_detail") or "")),
        request_body=req_body, response_body=resp_body,
    )
    print(f"[quota] check {p.label} ({p.model}): {res['status']} {res['status_detail']}")
