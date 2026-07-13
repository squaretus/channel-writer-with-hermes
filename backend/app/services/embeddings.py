"""Эмбеддинг текста через активный embedding-провайдера реестра (та же цепочка, что и chat, но
category="embedding"). Переиспользует OpenAI-совместимый POST /embeddings (как run_embedding_test).

Клиент httpx передаётся параметром (инъекция для тестов, как run_provider_test)."""
from __future__ import annotations

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.llm_provider import LlmProvider
from .llm_providers import list_providers, ordered_candidates
from .provider_types import auth_headers


# extra_params (openai_compat) не может переопределить сам контент запроса.
_EMBED_PROTECTED = frozenset({"model", "input"})


async def get_embedding_provider(session: AsyncSession) -> LlmProvider | None:
    """Основной живой embedding-провайдер (quota-aware цепочка category=embedding). None → эмбеддинга нет."""
    chain = ordered_candidates(await list_providers(session), category="embedding")
    return chain[0] if chain else None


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
    # порядок гарантируем по полю index (провайдеры обычно и так по порядку, но не полагаемся)
    ordered = sorted(data, key=lambda d: d.get("index", 0))
    return [d.get("embedding") or [] for d in ordered]
