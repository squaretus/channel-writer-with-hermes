"""Эмбеддинг текста через активный embedding-провайдера реестра (та же цепочка, что и chat, но
category="embedding"). Переиспользует OpenAI-совместимый POST /embeddings (как run_embedding_test).

Клиент httpx передаётся параметром (инъекция для тестов, как run_provider_test)."""
from __future__ import annotations

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.llm_provider import LlmProvider
from .llm_providers import list_providers, primary_provider
from .provider_types import auth_headers


_EMBED_PROTECTED = frozenset({"model", "input"})


# Версия СОСТАВА эмбеддируемого текста. Меняется вместе с тем, что кладём в вектор (v1 — только
# заголовок; v2 — заголовок + саммари поста ради дедупа событий). Часть ключа indexed_by → смена
# состава сама помечает старый индекс неактуальным и переиндекс идёт обычным бэклогом.
TEXT_SCHEMA_VERSION = "v2"


def model_key(provider: LlmProvider) -> str:
    """Ключ коллекции = провайдер+модель+версия состава текста (размерность детерминирована моделью).
    Хранится в indexed_by: «есть ли у записи актуальный индекс». Смена модели ИЛИ состава текста →
    другой ключ → переиндекс."""
    return f"{provider.provider_type}:{provider.model}:{TEXT_SCHEMA_VERSION}"


async def get_embedding_provider(session: AsyncSession) -> LlmProvider | None:
    """Основной (СТАБИЛЬНЫЙ по позиции, без quota-ротации) embedding-провайдер — модель-владелец
    коллекции Qdrant. ОБЩИЙ для индексации и поиска, поэтому они всегда совпадают по модели/размерности.
    Кулдаун не меняет выбор (иначе поиск ушёл бы в чужую коллекцию). None → embedding-провайдера нет."""
    return primary_provider(await list_providers(session), category="embedding")


def build_embedding_body(provider: LlmProvider, texts) -> dict:
    """Тело /embeddings: {model, input} + доп-параметры провайдера (extra_params, только openai_compat;
    напр. encoding_format='float' для строгого vLLM за LiteLLM). model/input переопределить нельзя."""
    body = {"model": provider.model, "input": texts}
    for k, v in (getattr(provider, "extra_params", None) or {}).items():
        if k not in _EMBED_PROTECTED:
            body[k] = v
    return body


async def embed_texts(
    client: httpx.AsyncClient, provider: LlmProvider, texts: list[str]
) -> list[list[float]]:
    """Векторизовать список строк одним запросом. Возвращает вектора в порядке texts.
    Пустой texts → []. Бросает на не-200/сетевой сбой (вызывающий решает, что делать)."""
    if not texts:
        return []
    url = provider.base_url.rstrip("/") + "/embeddings"
    body = build_embedding_body(provider, texts)
    headers = {**auth_headers(provider.api_key), "Content-Type": "application/json"}
    r = await client.post(url, json=body, headers=headers, timeout=60)
    r.raise_for_status()
    data = r.json().get("data") or []
    ordered = sorted(data, key=lambda d: d.get("index", 0))
    return [d.get("embedding") or [] for d in ordered]
