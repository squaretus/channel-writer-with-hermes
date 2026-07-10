"""Учёт использования LLM-провайдеров: извлечение usage из ответов (обычных и SSE-стримов),
fire-and-forget запись в llm_usage и агрегаты для дашборда «Использование».

Извлечение — PURE (тестируется без сети/БД). Запись НИКОГДА не роняет вызывающего: своя
SessionLocal, любое исключение глотается с print — учёт вторичен относительно трафика.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta

from sqlalchemy import Integer, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.llm_usage import LlmUsage

SOURCES = ("proxy", "test", "probe")

# Кап тел запроса/ответа (пишутся только при ошибке): тело Hermes-запроса 30–100КБ проходит
# целиком, но патологию (гигантский ответ/зацикленный стрим) в БД не тащим.
_BODY_CAP = 200_000
_CAP_MARK = "\n…[обрезано]"

Tokens = tuple[int | None, int | None, int | None]


def cap_body(text: str | None) -> str:
    """PURE: обрезка тела до _BODY_CAP с явным маркером (деталка честно показывает усечение)."""
    if not text:
        return ""
    if len(text) <= _BODY_CAP:
        return text
    return text[: _BODY_CAP - len(_CAP_MARK)] + _CAP_MARK


def extract_usage(data: dict) -> Tokens:
    """PURE: (prompt, completion, total) из chat-ответа OpenAI-формата.
    Фолбэк — `x_groq.usage` (Groq кладёт usage туда в финальном стрим-кадре). Мусор → None'ы."""
    if not isinstance(data, dict):
        return (None, None, None)
    usage = data.get("usage")
    if not isinstance(usage, dict) or not usage:
        xg = data.get("x_groq")
        usage = xg.get("usage") if isinstance(xg, dict) else None
    if not isinstance(usage, dict):
        return (None, None, None)

    def _int(key: str) -> int | None:
        v = usage.get(key)
        return v if isinstance(v, int) else None

    return (_int("prompt_tokens"), _int("completion_tokens"), _int("total_tokens"))


def extract_stream_usage(tail: str) -> Tokens:
    """PURE: usage из ХВОСТА SSE-стрима (провайдеры кладут его в финальный data-кадр при
    stream_options.include_usage). Идём по `data: {...}`-кадрам С КОНЦА, берём первый с usage;
    `[DONE]` и битые кадры пропускаем."""
    for line in reversed(tail.splitlines()):
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[len("data:"):].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            frame = json.loads(payload)
        except ValueError:
            continue
        tokens = extract_usage(frame)
        if any(t is not None for t in tokens):
            return tokens
    return (None, None, None)


def extract_stream_error(tail: str) -> str:
    """PURE: текст ошибки из ХВОСТА SSE-стрима. Groq (и другие) умеют вернуть 200 и открыть стрим,
    а потом отдать ошибку КАДРОМ (например «tool call validation failed») — HTTP-статусом её не
    поймать. Идём по data-кадрам с конца, ищем ключ `error`. Нет ошибки → ""."""
    for line in reversed(tail.splitlines()):
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[len("data:"):].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            frame = json.loads(payload)
        except ValueError:
            continue
        err = frame.get("error") if isinstance(frame, dict) else None
        if isinstance(err, dict):
            msg = err.get("message")
            return (msg if isinstance(msg, str) and msg else json.dumps(err, ensure_ascii=False))[:500]
        if isinstance(err, str) and err:
            return err[:500]
    return ""


async def record_usage(
    *,
    provider_id: uuid.UUID | None,
    provider_label: str,
    model: str,
    source: str,
    status_code: int,
    streamed: bool = False,
    latency_ms: int | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    total_tokens: int | None = None,
    error_detail: str = "",
    request_body: str = "",
    response_body: str = "",
) -> None:
    """Fire-and-forget запись строки учёта. Ошибка БД НЕ пробрасывается — трафик важнее учёта.
    Тела запроса/ответа передаются ТОЛЬКО ошибочными ветками (у успешных — пусто)."""
    from ..database import SessionLocal  # локально: модуль импортируется из pure-тестов без БД

    try:
        async with SessionLocal() as session:
            session.add(LlmUsage(
                provider_id=provider_id, provider_label=provider_label[:100], model=model[:200],
                source=source, status_code=status_code, streamed=streamed, latency_ms=latency_ms,
                prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                total_tokens=total_tokens, error_detail=(error_detail or "")[:500],
                request_body=cap_body(request_body), response_body=cap_body(response_body),
            ))
            await session.commit()
    except Exception as e:  # noqa: BLE001 — учёт не должен ронять прокси/тест/пробу
        print(f"[llm-usage] запись не удалась: {e}")


def pick_bucket(start: datetime | None, end: datetime | None) -> str:
    """PURE: гранулярность таймлайна — hour для периода ≤48ч, day для более длинных/бесконечных."""
    if start is not None and end is not None and (end - start) <= timedelta(hours=48):
        return "hour"
    return "day"


def _base_filters(q, start, end, sources: list[str]):
    if start is not None:
        q = q.where(LlmUsage.created_at >= start)
    if end is not None:
        q = q.where(LlmUsage.created_at <= end)
    return q.where(LlmUsage.source.in_(sources))


async def usage_summary(
    session: AsyncSession, *, start: datetime | None, end: datetime | None, sources: list[str]
) -> list[dict]:
    """Свод по провайдерам: запросы, ошибки, суммы токенов (сортировка по токенам убыв.)."""
    q = _base_filters(
        select(
            LlmUsage.provider_id,
            LlmUsage.provider_label,
            func.count().label("requests"),
            func.sum(case((LlmUsage.status_code != 200, 1), else_=0)).cast(Integer).label("errors"),
            func.coalesce(func.sum(LlmUsage.prompt_tokens), 0).label("prompt_tokens"),
            func.coalesce(func.sum(LlmUsage.completion_tokens), 0).label("completion_tokens"),
            func.coalesce(func.sum(LlmUsage.total_tokens), 0).label("total_tokens"),
        ),
        start, end, sources,
    ).group_by(LlmUsage.provider_id, LlmUsage.provider_label)
    rows = (await session.execute(q)).all()
    out = [dict(r._mapping) for r in rows]
    out.sort(key=lambda r: r["total_tokens"], reverse=True)
    return out


async def usage_timeline(
    session: AsyncSession, *, start: datetime | None, end: datetime | None,
    sources: list[str], bucket: str,
) -> list[dict]:
    """Точки таймлайна: (бакет времени × провайдер) → токены и запросы."""
    ts = func.date_trunc(bucket, LlmUsage.created_at).label("ts")
    q = _base_filters(
        select(
            ts,
            LlmUsage.provider_label.label("label"),
            func.coalesce(func.sum(LlmUsage.total_tokens), 0).label("total_tokens"),
            func.count().label("requests"),
        ),
        start, end, sources,
    ).group_by("ts", LlmUsage.provider_label).order_by("ts")
    rows = (await session.execute(q)).all()
    return [dict(r._mapping) for r in rows]


async def recent_usage(
    session: AsyncSession, *, start: datetime | None, end: datetime | None,
    sources: list[str], limit: int = 50,
) -> list[dict]:
    """Последние запросы периода (таблица дашборда). Тела в список НЕ тянем (могут быть по
    200КБ на строку) — только флаг has_bodies; сами тела отдаёт usage_detail по клику."""
    q = _base_filters(
        select(
            LlmUsage.id, LlmUsage.created_at, LlmUsage.provider_label, LlmUsage.model,
            LlmUsage.source, LlmUsage.status_code, LlmUsage.streamed, LlmUsage.latency_ms,
            LlmUsage.prompt_tokens, LlmUsage.completion_tokens, LlmUsage.error_detail,
            ((LlmUsage.request_body != "") | (LlmUsage.response_body != "")).label("has_bodies"),
        ),
        start, end, sources,
    ).order_by(LlmUsage.created_at.desc()).limit(limit)
    rows = (await session.execute(q)).all()
    return [dict(r._mapping) for r in rows]


async def usage_detail(session: AsyncSession, usage_id: uuid.UUID) -> LlmUsage | None:
    """Деталка запроса для диалога на /usage: все поля, включая тела."""
    return await session.get(LlmUsage, usage_id)
