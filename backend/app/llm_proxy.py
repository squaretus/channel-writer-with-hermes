"""Тонкий OpenAI-совместимый ПРОКСИ: Hermes всегда ходит сюда, а мы форвардим к реальному провайдеру,
собирая запрос под КАЖДОГО по его доке (services/llm_adapt), делаем quota-aware failover и стрим-passthrough.

Заодно источник истины по квотам: статус/остаток/кулдаун обновляются из РЕАЛЬНЫХ ответов провайдеров
(services/quota.parse_probe) — активный опрос не нужен.
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone

import httpx
from fastapi import Response
from fastapi.responses import JSONResponse, StreamingResponse

from .database import SessionLocal
from .models.llm_provider import LlmProvider
from .services import llm_providers as prov_svc
from .services.llm_adapt import adapt_request
from .services.net_guard import UnsafeUrlError, assert_public_url_async
from .services.provider_types import auth_headers
from .services.llm_usage import (
    extract_stream_error,
    extract_stream_usage,
    extract_usage,
    record_usage,
)
from .services.quota import parse_probe

# Хвост SSE-стрима для поиска usage-кадра (финальный кадр маленький — 16КБ с запасом).
_USAGE_TAIL_BYTES = 16384

# Общий async-клиент (backend — один воркер). read большой: LLM-стрим долгий.
_client = httpx.AsyncClient(timeout=httpx.Timeout(connect=10.0, read=300.0, write=30.0, pool=10.0))

# Заголовки ответа провайдера, которые НЕ релеим (hop-by-hop / рассинхрон длины).
_DROP_RESP_HEADERS = {"content-length", "content-encoding", "transfer-encoding", "connection"}


async def _ordered_candidates() -> list[LlmProvider]:
    """Годные провайдеры в порядке проб. Сама логика порядка — в services.llm_providers
    .ordered_candidates (единый источник истины: её же использует role в админ-выдаче)."""
    async with SessionLocal() as session:
        providers = await prov_svc.list_providers(session)
    return prov_svc.ordered_candidates(providers, datetime.now(timezone.utc))


async def _update_status(provider_id, status_code: int, headers: httpx.Headers, body_text: str) -> None:
    now = datetime.now(timezone.utc)
    res = parse_probe(status_code, {k.lower(): v for k, v in headers.items()}, body_text, now)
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


def _passthrough_headers(h: httpx.Headers) -> dict:
    return {k: v for k, v in h.items() if k.lower() not in _DROP_RESP_HEADERS}


# Ссылки на фоновые записи учёта — иначе create_task-таску может собрать GC до выполнения.
_bg_tasks: set[asyncio.Task] = set()


def _record_usage_bg(**kw) -> None:
    """Запись учёта ОТДЕЛЬНОЙ таской на loop'е. Внутри finally стрим-генератора await нельзя:
    уборка StreamingResponse отменяет request-таску, CancelledError (BaseException) пролетает
    мимо except Exception в record_usage — строки учёта 200-стримов терялись."""
    t = asyncio.get_running_loop().create_task(record_usage(**kw))
    _bg_tasks.add(t)
    t.add_done_callback(_bg_tasks.discard)


def _dump_body(adapted: dict) -> str:
    """PURE: тело запроса для деталки ошибки (JSON как ушёл провайдеру, без заголовков —
    ключей там нет). Зовётся ТОЛЬКО из ошибочных веток — у успешных тела не пишем."""
    try:
        return json.dumps(adapted, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(adapted)


# Мосты нативного Tool Search Hermes (прогрессивное раскрытие тулов): через них модель зовёт
# отложенные тулы. Прямые тулы остаются в схеме запроса и зовутся по имени.
_TOOL_SEARCH_BRIDGES = {"tool_search", "tool_describe", "tool_call"}


def _inject_routing_contract(body: dict) -> bool:
    """PURE-ish (мутирует body['messages'] на месте): при включённом Tool Search Hermes даёт модели
    мост `tool_call` для отложенных тулов, но часть тулов остаётся ПРЯМЫМИ (видны схемой). Слабая
    модель заворачивает и прямой тул в tool_call → Hermes отвечает «not a deferrable tool» → модель
    зацикливается на повторном tool_call. Добавляем короткий контракт в system-промпт: прямые тулы —
    точным именем, tool_call — только для остальных, при ошибке не повторять. Список прямых тулов
    берём из РЕАЛЬНОГО tools запроса → контракт подстраивается, если Hermes сменит split. No-op, если
    моста tool_call в запросе нет (Tool Search off) → инъекция безопасна при любом режиме.
    Возвращает True, если контракт добавлен (для лога)."""
    names = [(t.get("function") or {}).get("name", "") for t in (body.get("tools") or [])]
    if "tool_call" not in names:
        return False
    msgs = body.get("messages")
    if not isinstance(msgs, list):
        return False
    direct = [n for n in names if n and n not in _TOOL_SEARCH_BRIDGES]
    lines = [
        "Контракт вызова тулов (Tool Search включён):",
        "Прямой тул вызывай ТОЧНЫМ именем функции, НЕ через tool_call.",
    ]
    if direct:
        lines.append("Прямые тулы этого запроса: " + ", ".join(direct) + ".")
    lines.append("tool_call/tool_search/tool_describe — только для тулов, которых НЕТ в списке прямых.")
    lines.append(
        'Если пришло "not a deferrable tool" — повтори РОВНО ОДИН раз прямым именем и НЕ повторяй тот же tool_call.'
    )
    contract = "\n".join(lines)
    first = msgs[0] if msgs else None
    if isinstance(first, dict) and first.get("role") == "system" and isinstance(first.get("content"), str):
        msgs[0] = {**first, "content": first["content"].rstrip() + "\n\n" + contract}
    else:
        msgs.insert(0, {"role": "system", "content": contract})
    return True


def _inject_stream_usage(adapted: dict) -> dict:
    """PURE: в stream-запросе просим провайдера отдать usage финальным кадром
    (OpenAI-compat `stream_options.include_usage`). Явно заданный клиентом stream_options
    не перетираем; не-stream запросы не трогаем."""
    if adapted.get("stream"):
        adapted.setdefault("stream_options", {"include_usage": True})
    return adapted


async def proxy_chat(body: dict) -> Response:
    """Форвард chat/completions к первому рабочему провайдеру (failover до первого байта)."""
    candidates = await _ordered_candidates()
    if not candidates:
        return JSONResponse(status_code=503, content={"error": {"message": "нет настроенных LLM-провайдеров"}})

    want_stream = bool(body.get("stream"))
    # Диагностика: какие tools РЕАЛЬНО пришли от Hermes (Groq валидирует tool-вызовы по этому
    # списку; «attempted to call tool X which was not in request.tools» = X тут отсутствовал).
    tool_names = [
        (t.get("function") or {}).get("name", "?") for t in (body.get("tools") or [])
    ]
    # Tool Search on: подстраховать роутинг тулов контрактом в system (гасит loop на «not a
    # deferrable tool»). No-op, если моста tool_call в запросе нет.
    routed = _inject_routing_contract(body)
    print(
        f"[proxy] msgs={len(body.get('messages') or [])} stream={want_stream} "
        f"tools={len(tool_names)} routing_contract={'+' if routed else '-'}: "
        f"{', '.join(tool_names) if tool_names else '—'}"
    )
    errors: list[str] = []

    for prov in candidates:
        adapted = _inject_stream_usage(adapt_request(
            body, model=prov.model, max_tokens=prov.max_tokens,
            provider_type=prov.provider_type, reasoning_effort=prov.reasoning_effort,
            extra_params=prov.extra_params,
        ))
        if prov.provider_type == "openai_compat":
            try:
                await assert_public_url_async(prov.base_url)
            except UnsafeUrlError as e:
                await _update_status(prov.id, 0, httpx.Headers(), f"адрес заблокирован: {e}")
                errors.append(f"{prov.label}: адрес заблокирован")
                continue
        url = prov.base_url.rstrip("/") + "/chat/completions"
        # Ollama без ключа — без Authorization (auth_headers сам решает).
        auth = {**auth_headers(prov.api_key), "Content-Type": "application/json"}
        t0 = time.monotonic()
        try:
            req = _client.build_request("POST", url, json=adapted, headers=auth)
            resp = await _client.send(req, stream=True)
        except Exception as e:  # noqa: BLE001 — сетевые/DNS
            await _update_status(prov.id, 0, httpx.Headers(), f"нет связи: {e}")
            await record_usage(
                provider_id=prov.id, provider_label=prov.label, model=prov.model,
                source="proxy", status_code=0, streamed=want_stream,
                latency_ms=int((time.monotonic() - t0) * 1000),
                error_detail=f"нет связи: {e}",
                request_body=_dump_body(adapted),
            )
            errors.append(f"{prov.label}: нет связи")
            continue

        if resp.status_code == 200:
            # Успех — статус обновляем из заголовков (Groq remaining), фиксируем провайдера и стримим.
            await _update_status(prov.id, 200, resp.headers, "")
            headers = _passthrough_headers(resp.headers)
            if want_stream:
                async def _gen():
                    # aiter_bytes (не aiter_raw): httpx распаковывает gzip → отдаём чистый SSE
                    # (content-encoding мы сняли в _DROP_RESP_HEADERS, так что данные должны быть распакованы).
                    # Копим хвост стрима: провайдер кладёт usage в финальный data-кадр
                    # (stream_options.include_usage) — учёт пишем ПОСЛЕ конца стрима.
                    tail = b""
                    try:
                        async for chunk in resp.aiter_bytes():
                            tail = (tail + chunk)[-_USAGE_TAIL_BYTES:]
                            yield chunk
                    finally:
                        tail_text = tail.decode("utf-8", "replace")
                        pt, ct, tt = extract_stream_usage(tail_text)
                        # Ошибка КАДРОМ внутри 200-стрима (Groq: tool validation и т.п.) —
                        # HTTP-статусом её не видно, ловим по хвосту.
                        stream_err = extract_stream_error(tail_text) if tt is None else ""
                        _record_usage_bg(
                            provider_id=prov.id, provider_label=prov.label, model=prov.model,
                            source="proxy", status_code=200, streamed=True,
                            latency_ms=int((time.monotonic() - t0) * 1000),
                            prompt_tokens=pt, completion_tokens=ct, total_tokens=tt,
                            error_detail=stream_err,
                            # Тела — только при in-stream ошибке: запрос + хвост потока (кадр ошибки там).
                            request_body=_dump_body(adapted) if stream_err else "",
                            response_body=tail_text if stream_err else "",
                        )
                        try:
                            await resp.aclose()
                        except Exception:  # noqa: BLE001 — уборка соединения не важнее учёта
                            pass
                return StreamingResponse(
                    _gen(), status_code=200,
                    media_type=resp.headers.get("content-type", "text/event-stream"),
                    headers=headers,
                )
            content = await resp.aread()
            await resp.aclose()
            try:
                pt, ct, tt = extract_usage(json.loads(content))
            except ValueError:
                pt = ct = tt = None
            await record_usage(
                provider_id=prov.id, provider_label=prov.label, model=prov.model,
                source="proxy", status_code=200, streamed=False,
                latency_ms=int((time.monotonic() - t0) * 1000),
                prompt_tokens=pt, completion_tokens=ct, total_tokens=tt,
            )
            return Response(content=content, status_code=200,
                            media_type=resp.headers.get("content-type", "application/json"))

        # Не-200 — читаем тело, пишем статус (429→кулдаун, 4xx→ошибка), пробуем следующего.
        err_body = await resp.aread()
        await resp.aclose()
        err_text = err_body.decode("utf-8", "replace")
        await _update_status(prov.id, resp.status_code, resp.headers, err_text)
        await record_usage(
            provider_id=prov.id, provider_label=prov.label, model=prov.model,
            source="proxy", status_code=resp.status_code, streamed=want_stream,
            latency_ms=int((time.monotonic() - t0) * 1000),
            error_detail=err_text,
            request_body=_dump_body(adapted), response_body=err_text,
        )
        errors.append(f"{prov.label}: HTTP {resp.status_code}")

    # Все провайдеры недоступны.
    return JSONResponse(
        status_code=502,
        content={"error": {"message": "все LLM-провайдеры недоступны: " + "; ".join(errors)}},
    )
