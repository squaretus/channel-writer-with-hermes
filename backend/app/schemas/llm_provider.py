"""Схемы LLM-провайдеров. Наружу (админка) api_key не отдаём — только флаг/хвост; сырой ключ
уходит лишь во внутренний agent-config для синк-цикла hermes."""
from __future__ import annotations

import json
import uuid
from datetime import datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from ..services.provider_types import (
    PROTECTED_BODY_KEYS,
    resolve_base_url,
    supports_extra_params,
)

ProviderTypeId = Literal[
    "gemini", "openrouter", "groq", "opencode", "ollama", "ollama_cloud", "kilocode", "openai_compat"
]

# Вкладка провайдера: текстовые (chat) | эмбеддинг | распознавание речи. Immutable после создания.
ProviderCategory = Literal["chat", "embedding", "speech"]


def _clean_base_url(v: str) -> str:
    """Нормализация base_url: это БАЗА OpenAI-совместимого API (например https://host/v1) —
    прокси/проверки сами дописывают /chat/completions и /models. Пользователь часто вставляет
    полный эндпоинт из доки (кейс OpenCode Zen) → срезаем хвост, иначе запрос уходит на
    …/chat/completions/chat/completions и ловит HTML-404."""
    v = v.strip().rstrip("/")
    if not v.lower().startswith(("http://", "https://")):
        raise ValueError("base_url должен начинаться с http:// или https://")
    if v.lower().endswith("/chat/completions"):
        v = v[: -len("/chat/completions")]
    return v.rstrip("/")


def _clean_extra_params(v: dict) -> dict:
    """Доп-параметры тела запроса: только словарь, без служебных ключей, разумного размера."""
    if not isinstance(v, dict):
        raise ValueError("extra_params должен быть JSON-объектом")
    bad = sorted(set(v) & PROTECTED_BODY_KEYS)
    if bad:
        raise ValueError(f"служебные ключи нельзя переопределять: {', '.join(bad)}")
    if len(json.dumps(v, ensure_ascii=False)) > 2000:
        raise ValueError("extra_params слишком большой (лимит ~2000 символов)")
    return v


class LlmProviderCreate(BaseModel):
    """position клиент НЕ задаёт — сервер сам ставит новый провайдер в конец цепочки.
    provider_type — из реестра (services/provider_types.py): у fixed-типов base_url клиента
    ИГНОРИРУЕТСЯ (ставится реестровый), у ollama берётся дефолт, у openai_compat — обязателен."""

    label: str
    provider_type: ProviderTypeId
    category: ProviderCategory = "chat"
    base_url: str | None = None
    api_key: str = ""
    model: str
    max_tokens: int | None = None
    enabled: bool = True
    reasoning_effort: str = "off"
    extra_params: dict = {}

    @field_validator("extra_params")
    @classmethod
    def _extra(cls, v: dict) -> dict:
        return _clean_extra_params(v)

    @model_validator(mode="after")
    def _resolve_urls(self) -> "LlmProviderCreate":
        self.base_url = _clean_base_url(resolve_base_url(self.provider_type, self.base_url))
        if self.extra_params and not supports_extra_params(self.provider_type):
            raise ValueError("доп-параметры поддерживает только OpenAI-совместимый тип")
        return self


class LlmProviderUpdate(BaseModel):
    """position через PATCH не меняется — только атомарный POST /{id}/move (сервер владеет порядком).
    provider_type immutable (поля здесь нет); запреты «base_url у fixed-типа» и «extra_params у
    не-generic» проверяет сервис (тип знает только он)."""

    label: str | None = None
    base_url: str | None = None
    api_key: str | None = None  # None → не менять; "" → очистить
    model: str | None = None
    max_tokens: int | None = None
    enabled: bool | None = None
    monitor_enabled: bool | None = None
    reasoning_effort: str | None = None
    extra_params: dict | None = None

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, v: str | None) -> str | None:
        return None if v is None else _clean_base_url(v)

    @field_validator("extra_params")
    @classmethod
    def _extra(cls, v: dict | None) -> dict | None:
        return None if v is None else _clean_extra_params(v)


class ProviderMove(BaseModel):
    """POST /admin/llm-providers/{id}/move: сдвиг в цепочке фолбэка на одну позицию."""

    direction: Literal["up", "down"]


class LlmProviderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    provider_type: str = "openai_compat"
    category: str = "chat"
    extra_params: dict = {}
    base_url: str
    model: str
    max_tokens: int | None
    position: int
    enabled: bool
    created_at: datetime
    api_key_set: bool  # ключ задан?
    api_key_head: str  # первые 8 символов для распознавания (или "")
    reasoning_effort: str = "off"  # off | none | low | medium | high
    # Роль в цепочке — С СЕРВЕРА, quota-aware (та же логика, что реальный роутинг llm-прокси):
    # primary | fallback (+role_index=N) | no_key | disabled. None — в одиночных ответах
    # (PATCH/POST), где нет контекста всего списка.
    role: str | None = None
    role_index: int | None = None
    # Статус/квота (quota-монитор)
    status: str = "unknown"          # unknown | ok | limited | error
    status_detail: str = ""
    cooldown_until: datetime | None = None
    remaining_requests: int | None = None
    remaining_tokens: int | None = None
    limit_requests: int | None = None
    limit_tokens: int | None = None
    checked_at: datetime | None = None
    monitor_enabled: bool = True
    models_fetched_at: datetime | None = None  # когда кэш моделей обновлялся (стейл-бейдж в UI)


class ProviderTypeOut(BaseModel):
    """GET /admin/llm-provider-types: реестр типов для формы добавления в админке."""

    id: str
    title: str
    base_url: str | None            # фиксированный/дефолтный; None — обязателен от клиента
    base_url_editable: bool
    needs_key: bool
    token_param: str                # max_tokens | max_completion_tokens (подпись поля капа в UI)
    supports_extra_params: bool
    categories: list[str]           # вкладки, для которых тип годится (chat | embedding | speech)


class ModelsByTypeIn(BaseModel):
    """POST /admin/llm-provider-types/{type}/models: список моделей ДО сохранения провайдера
    (форма добавления). POST — чтобы ключ не попадал в URL/логи."""

    api_key: str = ""
    base_url: str | None = None  # для editable-типов (ollama/openai_compat)
    category: ProviderCategory = "chat"  # какие модели листать: текст | эмбеддинг | распознавание речи


class LlmProviderTestOut(BaseModel):
    """POST /admin/llm-providers/{id}/test: ЕДИНАЯ проверка провайдера — живой запрос + latency +
    попутное обновление quota-статуса. chat → ответ модели; embedding → вектор строки."""

    ok: bool
    kind: str = "chat"                       # chat | embedding — что за тест (форма результата в UI)
    content: str | None = None               # chat: ответ модели; embedding: краткое описание вектора
    embedding_dims: int | None = None        # embedding: размерность вектора
    embedding_preview: list[float] | None = None  # embedding: первые компоненты вектора
    error: str | None = None
    latency_ms: int | None = None


# --- внутренний контракт для синк-цикла hermes (с сырыми ключами) ---

class ProviderRuntime(BaseModel):
    provider: str = "custom"
    base_url: str
    api_key: str
    key_env: str  # имя env-ключа, выведенное из host base_url (GROQ_API_KEY, OPENROUTER_API_KEY…)
    model: str
    max_tokens: int | None = None


class AgentConfig(BaseModel):
    primary: ProviderRuntime | None = None
    fallbacks: list[ProviderRuntime] = []
    revision: str  # хэш конфига — синк применяет, только если изменился
