"""Реестр ТИПОВ LLM-провайдеров — single source of truth поведения per-type.

Провайдер добавляется ВЫБОРОМ типа (не свободным base_url): у типа заведомо известны base_url,
нужен ли ключ, каким параметром капится output (OpenCode/Groq на `max_tokens` ломаются/deprecated —
им нужен `max_completion_tokens`, anomalyco/opencode#5421) и способ листинга моделей.
Модуль pure (без app-импортов): его читают схемы, адаптация запросов, роуты и фронт
(через GET /admin/llm-provider-types).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

# Служебные ключи тела chat/completions — extra_params их переопределять НЕ может
# (защита и на валидации схем, и при мердже в adapt_request).
PROTECTED_BODY_KEYS = frozenset({"model", "messages", "stream", "tools", "tool_choice", "stream_options"})

TokenParam = Literal["max_tokens", "max_completion_tokens"]


@dataclass(frozen=True)
class ProviderType:
    id: str
    title: str
    base_url: str | None        # None — обязателен от клиента (openai_compat)
    base_url_editable: bool     # False — фиксирован реестром, клиентское значение игнорируется
    needs_key: bool             # False — работает без API-ключа (Ollama его игнорирует)
    token_param: TokenParam     # каким ключом слать output-cap
    supports_extra_params: bool  # JSON доп-параметров тела (только generic)
    categories: frozenset[str]   # вкладки, для которых тип годится: chat | embedding | speech


# Порядок словаря = порядок в UI формы добавления. categories — какие категории (вкладки) поддержаны:
# chat есть у всех; embedding — у кого есть эмбеддинг-модели; speech — распознавание речи (whisper).
REGISTRY: dict[str, ProviderType] = {
    t.id: t
    for t in (
        ProviderType("gemini", "Google Gemini",
                     "https://generativelanguage.googleapis.com/v1beta/openai",
                     False, True, "max_tokens", False, frozenset({"chat", "embedding"})),
        ProviderType("openrouter", "OpenRouter",
                     "https://openrouter.ai/api/v1",
                     False, True, "max_tokens", False, frozenset({"chat", "embedding"})),
        ProviderType("groq", "Groq",
                     "https://api.groq.com/openai/v1",
                     False, True, "max_completion_tokens", False, frozenset({"chat", "speech"})),
        ProviderType("opencode", "OpenCode Zen",
                     "https://opencode.ai/zen/v1",
                     False, True, "max_completion_tokens", False, frozenset({"chat"})),
        ProviderType("ollama", "Ollama Local",
                     "http://host.docker.internal:11434/v1",
                     True, False, "max_tokens", False, frozenset({"chat", "embedding"})),
        ProviderType("ollama_cloud", "Ollama Cloud",
                     "https://ollama.com/v1",
                     False, True, "max_tokens", False, frozenset({"chat"})),
        ProviderType("kilocode", "KiloCode",
                     "https://api.kilo.ai/api/gateway",
                     False, True, "max_tokens", False, frozenset({"chat"})),
        ProviderType("openai_compat", "OpenAI-совместимый",
                     None,
                     True, True, "max_tokens", True, frozenset({"chat", "embedding", "speech"})),
    )
}


def needs_key(type_id: str) -> bool:
    t = REGISTRY.get(type_id)
    return t.needs_key if t else True


def token_param(type_id: str) -> TokenParam:
    t = REGISTRY.get(type_id)
    return t.token_param if t else "max_tokens"


def supports_extra_params(type_id: str) -> bool:
    t = REGISTRY.get(type_id)
    return t.supports_extra_params if t else False


def resolve_base_url(type_id: str, client_value: str | None) -> str:
    """base_url по правилам типа: фиксированный — из реестра (клиентское игнорируется);
    редактируемый — клиентское или дефолт; нет ни того ни другого → ValueError."""
    t = REGISTRY.get(type_id)
    if t is None:
        raise ValueError(f"неизвестный тип провайдера: {type_id!r}")
    if not t.base_url_editable:
        return t.base_url or ""
    value = (client_value or "").strip() or (t.base_url or "")
    if not value:
        raise ValueError(f"для типа {type_id} нужен base_url")
    return value


def auth_headers(api_key: str | None) -> dict[str, str]:
    """Authorization только при непустом ключе (Ollama работает без него)."""
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


def provider_endpoint(provider, path: str) -> str:
    """URL эндпоинта провайдера: base_url без хвостового `/` + path (напр. `/chat/completions`)."""
    return provider.base_url.rstrip("/") + path


def provider_headers(provider) -> dict[str, str]:
    """Заголовки запроса к провайдеру: Authorization (если есть ключ) + JSON Content-Type."""
    return {**auth_headers(provider.api_key), "Content-Type": "application/json"}


def infer_type(base_url: str) -> str:
    """Эвристика «тип по base_url» — для backfill существующих строк и как фолбэк.
    Новые провайдеры несут provider_type явно."""
    u = (base_url or "").lower()
    if "groq.com" in u:
        return "groq"
    if "openrouter" in u:
        return "openrouter"
    if "googleapis.com" in u or "google" in u:
        return "gemini"
    if "opencode.ai" in u:
        return "opencode"
    if "kilo.ai" in u:
        return "kilocode"
    if "ollama.com" in u:            # облако — до локального (тоже содержит "ollama")
        return "ollama_cloud"
    if ":11434" in u or "ollama" in u:
        return "ollama"
    return "openai_compat"
