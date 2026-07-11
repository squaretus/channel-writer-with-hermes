"""Фоновое обновление кэша списка моделей провайдера (llm_providers.models_cache).

Модалка провайдера показывает кэш из БД мгновенно (GET /models — без сети), а обновление гоняем
в фоне (при открытии модалки, а также при create/смене model|api_key|base_url). Живой listing —
единственный сетевой вызов, вынесен сюда. По образцу quota_monitor (свой SessionLocal) + GC-guard
_bg_tasks из llm_proxy._record_usage_bg.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

import httpx

from ..database import SessionLocal
from ..models.llm_provider import LlmProvider
from .llm_models import list_models
from .provider_types import needs_key

# Ссылки на фоновые таски — иначе GC соберёт create_task до выполнения.
_bg_tasks: set[asyncio.Task] = set()


async def refresh_provider_models(provider_id: uuid.UUID) -> None:
    """Тянет живой список моделей провайдера (category-aware) и пишет в кэш. При ошибке fetch'а
    СОХРАНЯЕТ прежний models_cache (не затирает рабочий список), пишет только models_error."""
    async with SessionLocal() as session:
        p = await session.get(LlmProvider, provider_id)
        if p is None:
            return
        kind, base_url, api_key, category = p.provider_type, p.base_url, p.api_key, p.category

    if needs_key(kind) and not api_key:
        models, error = [], "нет ключа"
    else:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                models = await list_models(
                    client, kind=kind, base_url=base_url, api_key=api_key, category=category
                )
            models.sort(key=lambda x: (not x["free"], x["id"]))  # бесплатные — сверху
            error = ""
        except Exception as e:  # noqa: BLE001 — сеть/парсинг
            models, error = None, str(e)[:200]  # None → сохранить прежний кэш

    async with SessionLocal() as session:
        p = await session.get(LlmProvider, provider_id)
        if p is None:
            return
        if models is not None:
            p.models_cache = models
            p.models_fetched_at = datetime.now(timezone.utc)
        p.models_error = error
        await session.commit()


def schedule_models_refresh(provider_id: uuid.UUID) -> None:
    """Fire-and-forget обновление кэша (не блокирует ответ роута)."""
    t = asyncio.get_running_loop().create_task(refresh_provider_models(provider_id))
    _bg_tasks.add(t)
    t.add_done_callback(_bg_tasks.discard)
