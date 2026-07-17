"""Схемы LLM-провайдеров. Наружу (админка) api_key не отдаём — только флаг/хвост."""
from __future__ import annotations

import json
import uuid
from datetime import datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..config import HermesInstance
from ..services.provider_types import (
    PROTECTED_BODY_KEYS,
    resolve_base_url,
    supports_extra_params,
)

ProviderTypeId = Literal[
    "gemini", "openrouter", "groq", "opencode", "ollama", "ollama_cloud", "kilocode", "openai_compat"
]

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
    agents: list[HermesInstance] = Field(
        default_factory=lambda: ["personal", "editorial"]
    )

    @field_validator("extra_params")
    @classmethod
    def _extra(cls, v: dict) -> dict:
        return _clean_extra_params(v)

    @field_validator("agents")
    @classmethod
    def _agents(cls, v: list[HermesInstance]) -> list[HermesInstance]:
        return list(dict.fromkeys(v))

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
    api_key: str | None = None
    model: str | None = None
    max_tokens: int | None = None
    enabled: bool | None = None
    monitor_enabled: bool | None = None
    reasoning_effort: str | None = None
    extra_params: dict | None = None
    agents: list[HermesInstance] | None = None

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, v: str | None) -> str | None:
        return None if v is None else _clean_base_url(v)

    @field_validator("extra_params")
    @classmethod
    def _extra(cls, v: dict | None) -> dict | None:
        return None if v is None else _clean_extra_params(v)

    @field_validator("agents")
    @classmethod
    def _agents(cls, v: list[HermesInstance] | None) -> list[HermesInstance] | None:
        return None if v is None else list(dict.fromkeys(v))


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
    api_key_set: bool
    api_key_head: str
    reasoning_effort: str = "off"
    role: str | None = None
    role_index: int | None = None
    status: str = "unknown"
    status_detail: str = ""
    cooldown_until: datetime | None = None
    remaining_requests: int | None = None
    remaining_tokens: int | None = None
    limit_requests: int | None = None
    limit_tokens: int | None = None
    checked_at: datetime | None = None
    monitor_enabled: bool = True
    models_fetched_at: datetime | None = None
    agents: list[HermesInstance] = Field(default_factory=list)


class ProviderTypeOut(BaseModel):
    """GET /admin/llm-provider-types: реестр типов для формы добавления в админке."""

    id: str
    title: str
    base_url: str | None
    base_url_editable: bool
    needs_key: bool
    token_param: str
    supports_extra_params: bool
    categories: list[str]


class ModelsByTypeIn(BaseModel):
    """POST /admin/llm-provider-types/{type}/models: список моделей ДО сохранения провайдера
    (форма добавления). POST — чтобы ключ не попадал в URL/логи."""

    api_key: str = ""
    base_url: str | None = None
    category: ProviderCategory = "chat"


class LlmProviderTestOut(BaseModel):
    """POST /admin/llm-providers/{id}/test: ЕДИНАЯ проверка провайдера — живой запрос + latency +
    попутное обновление quota-статуса. chat → ответ модели; embedding → вектор строки."""

    ok: bool
    kind: str = "chat"
    content: str | None = None
    embedding_dims: int | None = None
    embedding_preview: list[float] | None = None
    error: str | None = None
    latency_ms: int | None = None
