"""Тесты pure-логики quota-монитора: разбор ответа провайдера + парсинг длительностей."""
from datetime import datetime, timezone

from app.services.quota import parse_duration, parse_probe

NOW = datetime(2026, 7, 7, 12, 0, tzinfo=timezone.utc)


def test_parse_duration_units():
    assert parse_duration("6s") == 6
    assert parse_duration("410ms") == 0.41
    assert parse_duration("1m30s") == 90
    assert parse_duration("20.6") == 20.6
    assert parse_duration(None) is None
    assert parse_duration("nonsense") is None


def test_probe_ok_parses_groq_remaining():
    """200 + Groq-заголовки → ok + остаток запросов/токенов"""
    h = {"x-ratelimit-remaining-requests": "14399", "x-ratelimit-remaining-tokens": "5959"}
    r = parse_probe(200, h, "", NOW)
    assert r["status"] == "ok"
    assert r["cooldown_until"] is None
    assert r["remaining_requests"] == 14399 and r["remaining_tokens"] == 5959


def test_probe_429_sets_cooldown_from_retry_after():
    """429 + retry-after → limited + cooldown_until = now + retry"""
    r = parse_probe(429, {"retry-after": "30"}, "", NOW)
    assert r["status"] == "limited"
    assert (r["cooldown_until"] - NOW).total_seconds() == 30


def test_probe_429_cooldown_from_groq_reset_header():
    r = parse_probe(429, {"x-ratelimit-reset-requests": "6s"}, "", NOW)
    assert r["status"] == "limited"
    assert (r["cooldown_until"] - NOW).total_seconds() == 6


def test_probe_429_cooldown_from_body_retry_in():
    """Gemini-стиль: заголовков нет, «retry in 20.6s» в теле"""
    body = '{"error":{"message":"Quota exceeded... Please retry in 20.6s."}}'
    r = parse_probe(429, {}, body, NOW)
    assert r["status"] == "limited"
    assert round((r["cooldown_until"] - NOW).total_seconds(), 1) == 20.6


def test_probe_429_cooldown_from_retry_after_ms():
    """OpenAI-совместимые: retry-after-ms (миллисекунды) → cooldown в секундах"""
    r = parse_probe(429, {"retry-after-ms": "1500"}, "", NOW)
    assert r["status"] == "limited"
    assert (r["cooldown_until"] - NOW).total_seconds() == 1.5


def test_probe_429_cooldown_from_openrouter_reset_epoch():
    """OpenRouter: x-ratelimit-reset — unix-epoch в мс (не длительность) → cooldown ≈ reset - now"""
    reset_ms = str(int((NOW.timestamp() + 45) * 1000))
    r = parse_probe(429, {"x-ratelimit-reset": reset_ms}, "", NOW)
    assert r["status"] == "limited"
    assert round((r["cooldown_until"] - NOW).total_seconds()) == 45


def test_probe_429_cooldown_from_gemini_retry_delay():
    """Gemini RetryInfo: структурный retryDelay «17s» в теле → cooldown 17с"""
    body = '{"error":{"details":[{"@type":"type.googleapis.com/google.rpc.RetryInfo","retryDelay":"17s"}]}}'
    r = parse_probe(429, {}, body, NOW)
    assert r["status"] == "limited"
    assert (r["cooldown_until"] - NOW).total_seconds() == 17


def test_probe_400_is_error_with_detail():
    r = parse_probe(400, {}, '{"error":{"message":"reasoning_effort is not supported"}}', NOW)
    assert r["status"] == "error"
    assert "reasoning_effort" in r["status_detail"]
    assert r["cooldown_until"] is None


def test_parse_chat_content_extracts_text():
    """Нормальный chat-ответ OpenAI-формата → текст ответа модели"""
    from app.services.quota import parse_chat_content

    data = {"choices": [{"message": {"content": "Я — большая языковая модель."}}]}
    assert parse_chat_content(data) == "Я — большая языковая модель."


def test_parse_chat_content_tolerates_broken_shapes():
    """Пустые choices / нет message / content=None или не строка → "" (тест провайдера не падает)"""
    from app.services.quota import parse_chat_content

    assert parse_chat_content({}) == ""
    assert parse_chat_content({"choices": []}) == ""
    assert parse_chat_content({"choices": [{}]}) == ""
    assert parse_chat_content({"choices": [{"message": {"content": None}}]}) == ""
    assert parse_chat_content({"choices": [{"message": {"content": ["chunks"]}}]}) == ""


def test_parse_chat_content_falls_back_to_reasoning():
    """content пуст, но есть reasoning_content (reasoning-модель сожгла бюджет на размышления,
    кейс deepseek-v4-flash-free на OpenCode Zen) → показываем reasoning с пометкой, не «пустой ответ»"""
    from app.services.quota import parse_chat_content

    data = {"choices": [{"message": {"content": "", "reasoning_content": "We are asked..."}}]}
    assert parse_chat_content(data) == "[ответ не успел, это reasoning] We are asked..."
    both = {"choices": [{"message": {"content": "Ответ.", "reasoning_content": "мысли"}}]}
    assert parse_chat_content(both) == "Ответ."
