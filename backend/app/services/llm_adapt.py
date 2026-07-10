"""Pure-логика адаптации OpenAI-запроса под КОНКРЕТНЫЙ ТИП провайдера (по их докам, без угадывания).

Прокси зовёт это на каждый форвард: снимает reasoning-мусор, что налепил Hermes, и ставит правильную
форму reasoning под тип из реестра provider_types. Тестируется без сети.

Формы reasoning (из доков):
- Gemini 2.5 (OpenAI-compat): top-level `reasoning_effort` (none/low/medium/high); `none` гасит thinking.
- OpenRouter: объект `reasoning: {effort: ...}` (НЕ top-level reasoning_effort/think).
- Groq: `reasoning_effort` ТОЛЬКО у reasoning-моделей; при tools + не gpt-oss добавляем `reasoning_format: hidden`.
- opencode/ollama/openai_compat: generic — top-level `reasoning_effort`, off → не слать ничего.

Output-cap: у opencode/groq — `max_completion_tokens` (OpenCode reasoning-модели ПАДАЮТ на
`max_tokens`, у Groq он deprecated), у остальных — `max_tokens`; ключ выбирает token_param типа.
"""
from __future__ import annotations

from urllib.parse import urlparse

from .provider_types import PROTECTED_BODY_KEYS, token_param

# Ключи, которыми Hermes управляет reasoning — снимаем их все, потом ставим свою правильную форму.
_STRIP_TOP = ("reasoning_effort", "reasoning", "think", "thinking", "thinking_config",
             "include_reasoning", "chat_template_kwargs")
_STRIP_EXTRA = ("google", "reasoning", "thinking", "thinking_config")


def provider_kind(base_url: str) -> str:
    """gemini | openrouter | groq | generic — ЭВРИСТИКА по host base_url.
    Продовые пути ходят по явному provider_type; это осталось для legacy/backfill-сценариев."""
    host = (urlparse(base_url).hostname or "").lower()
    if "groq.com" in host:
        return "groq"
    if "openrouter" in host:
        return "openrouter"
    if "googleapis.com" in host or "google" in host:
        return "gemini"
    return "generic"


def strip_reasoning(body: dict) -> dict:
    """Убрать ВСЕ reasoning-ключи (то, что добавил Hermes)."""
    for k in _STRIP_TOP:
        body.pop(k, None)
    eb = body.get("extra_body")
    if isinstance(eb, dict):
        for k in _STRIP_EXTRA:
            eb.pop(k, None)
        if not eb:
            body.pop("extra_body", None)
    return body


def _apply_reasoning(body: dict, kind: str, effort: str, has_tools: bool, model: str) -> None:
    effort = (effort or "off").strip().lower()
    if kind == "gemini":
        # Gemini 2.5 думает по умолчанию; "off"/"none" гасят thinking, иначе — уровень.
        body["reasoning_effort"] = "none" if effort in ("off", "none") else effort
        return
    if effort == "off":
        return  # не-reasoning модель (Groq llama / OpenRouter instruct) — не слать ничего
    if kind == "openrouter":
        body["reasoning"] = {"effort": effort}
    elif kind == "groq":
        body["reasoning_effort"] = effort
        if has_tools and "gpt-oss" not in (model or ""):
            body["reasoning_format"] = "hidden"  # Groq требует parsed/hidden при tools (кроме gpt-oss)
    else:
        body["reasoning_effort"] = effort


def _apply_token_cap(out: dict, provider_type: str, cap: int | None) -> None:
    """Output-cap ключом token_param типа. Входящий `max_tokens` всегда переносится под правильный
    ключ (у opencode/groq оставить `max_tokens` нельзя — ошибка/deprecated)."""
    key = token_param(provider_type)
    mt = out.pop("max_tokens", None)
    mt = mt if isinstance(mt, int) and mt > 0 else None
    if cap:
        mt = min(mt, cap) if mt else cap
    if mt:
        out[key] = mt


def adapt_request(
    body: dict, *, model: str, max_tokens: int | None, provider_type: str,
    reasoning_effort: str, extra_params: dict | None = None,
) -> dict:
    """Собрать запрос под ТИП провайдера: снять reasoning-мусор, подставить model, output-cap
    ключом token_param, reasoning в форме типа, в конце — мердж extra_params (openai_compat;
    служебные ключи пропускаются — защита в глубину поверх валидации схем).
    Возвращает НОВЫЙ dict (вход не мутирует)."""
    out = dict(body)
    strip_reasoning(out)
    out["model"] = model
    _apply_token_cap(out, provider_type, max_tokens)
    _apply_reasoning(out, provider_type, reasoning_effort, bool(out.get("tools")), model)
    for k, v in (extra_params or {}).items():
        if k not in PROTECTED_BODY_KEYS:
            out[k] = v
    return out
