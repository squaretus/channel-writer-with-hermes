"""Pure-логика quota-монитора: разбор ответа провайдера (заголовки/429) → статус/кулдаун/остаток.

Без сети — сам probe (httpx) в quota_monitor.py. Тайминг сброса лимита читаем по данным КАЖДОГО
провайдера (это же время фоновый ретрай-воркер использует как «когда перепробовать»):
- Groq: x-ratelimit-remaining/limit-requests/tokens + reset-* (напр. "6s", "410ms"), retry-after (сек);
- OpenAI-совместимые: retry-after-ms (мс);
- OpenRouter: x-ratelimit-reset — unix-epoch в мс (не длительность);
- Gemini: заголовков нет, тайминг в теле — «retry in Xs» или структурный RetryInfo retryDelay «Xs».
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

_DUR = re.compile(r"(\d+(?:\.\d+)?)\s*(ms|s|m|h)")


def parse_duration(s: str | None) -> float | None:
    """'6s'→6, '410ms'→0.41, '1m30s'→90, '20.6s'→20.6. None/непонятное → None."""
    if not s:
        return None
    s = s.strip()
    try:
        return float(s)
    except ValueError:
        pass
    total, found = 0.0, False
    for val, unit in _DUR.findall(s):
        found = True
        f = float(val)
        total += {"ms": f / 1000, "s": f, "m": f * 60, "h": f * 3600}[unit]
    return total if found else None


def _int(headers: dict, key: str) -> int | None:
    v = headers.get(key)
    if v is None:
        return None
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def _float(v) -> float | None:
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _epoch_delay(val, now: datetime) -> float | None:
    """OpenRouter x-ratelimit-reset — unix-epoch: >1e12 = мс, >1e9 = сек. Дельта до now (>0) или None.
    Маленькое число — это не epoch, а длительность в секундах (трактуем как reset-*)."""
    n = _float(val)
    if n is None or n <= 0:
        return None
    if n > 1e12:
        target = n / 1000
    elif n > 1e9:
        target = n
    else:
        return parse_duration(str(val))
    delay = target - now.timestamp()
    return delay if delay > 0 else None


def _retry_seconds(headers: dict, body_text: str, now: datetime) -> float:
    """Сколько ждать до сброса лимита по данным провайдера: retry-after-ms → retry-after → Groq reset-* →
    OpenRouter reset(epoch) → «retry in Xs»/RetryInfo retryDelay в теле → дефолт 60."""
    ms = _float(headers.get("retry-after-ms"))
    if ms is not None and ms >= 0:
        return ms / 1000
    for key in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
        sec = parse_duration(headers.get(key))
        if sec is not None:
            return sec
    epoch = _epoch_delay(headers.get("x-ratelimit-reset"), now)
    if epoch is not None:
        return epoch
    m = re.search(r"retry in ([\d.]+)\s*s", body_text or "", re.IGNORECASE)
    if m:
        return float(m.group(1))
    m = re.search(r'"retryDelay"\s*:\s*"([\d.]+)s"', body_text or "")
    if m:
        return float(m.group(1))
    return 60.0


def parse_probe(status_code: int, headers: dict, body_text: str, now: datetime) -> dict:
    """Результат probe → поля статуса провайдера.

    Возвращает: status (ok|limited|error), status_detail, cooldown_until, remaining_requests, remaining_tokens.
    headers — регистронезависимо (передавай уже lower-cased ключи).
    """
    rem_req = _int(headers, "x-ratelimit-remaining-requests")
    rem_tok = _int(headers, "x-ratelimit-remaining-tokens")
    lim_req = _int(headers, "x-ratelimit-limit-requests")
    lim_tok = _int(headers, "x-ratelimit-limit-tokens")
    limits = {"limit_requests": lim_req, "limit_tokens": lim_tok}

    if status_code == 200:
        return {
            "status": "ok", "status_detail": "",
            "cooldown_until": None,
            "remaining_requests": rem_req, "remaining_tokens": rem_tok, **limits,
        }
    if status_code == 429:
        sec = _retry_seconds(headers, body_text, now)
        return {
            "status": "limited", "status_detail": f"rate limit, сброс через ~{int(sec)}с",
            "cooldown_until": now + timedelta(seconds=sec),
            "remaining_requests": rem_req if rem_req is not None else 0, "remaining_tokens": rem_tok, **limits,
        }
    detail = (body_text or "")[:200].replace("\n", " ").strip() or f"HTTP {status_code}"
    return {
        "status": "error", "status_detail": detail,
        "cooldown_until": None,
        "remaining_requests": rem_req, "remaining_tokens": rem_tok, **limits,
    }


async def apply_probe_status(provider_id, res: dict, now: datetime) -> None:
    """Записать результат parse_probe в поля провайдера (status/остаток/кулдаун/checked_at).
    Общий путь для quota-монитора и прокси — оба обновляют статус из РЕАЛЬНЫХ ответов провайдера.
    I/O-часть модуля (импорты БД локальные — pure-функции остаются без app-зависимостей)."""
    from ..database import SessionLocal
    from ..models.llm_provider import LlmProvider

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


def parse_chat_content(data: dict) -> str:
    """PURE: текст ответа модели из chat-ответа OpenAI-формата (choices[0].message.content).
    content пуст, но есть reasoning_content (reasoning-модель сожгла весь бюджет на размышления,
    finish_reason=length — кейс deepseek-v4-flash-free на OpenCode Zen) → показываем его с пометкой:
    в тест-панели видно, ЧТО модель произвела, а не «пустой ответ».
    Нет структуры / не строки → "" (тест провайдера покажет пустой ответ, не упадёт)."""
    try:
        msg = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return ""
    if not isinstance(msg, dict):
        return ""
    content = msg.get("content")
    if isinstance(content, str) and content.strip():
        return content
    reasoning = msg.get("reasoning_content")
    if isinstance(reasoning, str) and reasoning.strip():
        return f"[ответ не успел, это reasoning] {reasoning}"
    return content if isinstance(content, str) else ""
