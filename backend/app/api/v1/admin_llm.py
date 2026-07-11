"""Админ-роутер LLM-провайдеров: CRUD + внутренний agent-config для синк-цикла hermes."""
from __future__ import annotations

import uuid

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...database import get_session
from ...models.llm_provider import LlmProvider
from ...schemas.llm_provider import (
    AgentConfig,
    LlmProviderCreate,
    LlmProviderOut,
    LlmProviderTestOut,
    LlmProviderUpdate,
    ModelsByTypeIn,
    ProviderCloneIn,
    ProviderMove,
    ProviderTypeOut,
    _clean_base_url,
)
from ...services import llm_providers as svc
from ...services.llm_models import list_models
from ...services.model_cache import refresh_provider_models, schedule_models_refresh
from ...services.provider_types import REGISTRY, needs_key, resolve_base_url

router = APIRouter(prefix="/admin", tags=["llm"])


def _outs_with_roles(providers) -> list[LlmProviderOut]:
    """Выдача списка с ролями (primary/fallback/no_key/disabled) — quota-aware, как реальный роутинг."""
    roles = svc.provider_roles(providers)
    return [svc.to_out(p, *roles[p.id]) for p in providers]


@router.get("/llm-providers", response_model=list[LlmProviderOut])
async def list_providers(session: AsyncSession = Depends(get_session)):
    return _outs_with_roles(await svc.list_providers(session))


@router.post("/llm-providers", response_model=LlmProviderOut, status_code=201)
async def create_provider(body: LlmProviderCreate, session: AsyncSession = Depends(get_session)):
    p = await svc.create_provider(session, body)
    schedule_models_refresh(p.id)  # прогреть кэш моделей в фоне
    return svc.to_out(p)


@router.patch("/llm-providers/{provider_id}", response_model=LlmProviderOut)
async def update_provider(
    provider_id: uuid.UUID, body: LlmProviderUpdate, session: AsyncSession = Depends(get_session)
):
    try:
        p = await svc.update_provider(session, provider_id, body)
    except ValueError as e:  # запрет типа / включение без модели
        raise HTTPException(status_code=422, detail=str(e))
    if p is None:
        raise HTTPException(status_code=404, detail="провайдер не найден")
    data = body.model_dump(exclude_unset=True)
    if {"model", "api_key", "base_url"} & data.keys():
        schedule_models_refresh(provider_id)  # состав моделей мог измениться → обновить кэш
    if "model" in data and (p.category or "chat") == "chat":
        # Смена модели → сразу проверить лимит ИМЕННО этой модели (chat-only проба, best-effort).
        from ...quota_monitor import check_provider as do_check

        try:
            await do_check(provider_id)
            await session.refresh(p)
        except Exception:  # noqa: BLE001
            pass
    return svc.to_out(p)


@router.post("/llm-providers/{provider_id}/move", response_model=list[LlmProviderOut])
async def move_provider(
    provider_id: uuid.UUID, body: ProviderMove, session: AsyncSession = Depends(get_session)
):
    """Атомарный сдвиг в цепочке фолбэка (вместо двух PATCH с фронта). Возвращает весь список."""
    providers = await svc.move_provider(session, provider_id, body.direction)
    if providers is None:
        raise HTTPException(status_code=404, detail="провайдер не найден")
    return _outs_with_roles(providers)


@router.delete("/llm-providers/{provider_id}", status_code=204)
async def delete_provider(provider_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    if not await svc.delete_provider(session, provider_id):
        raise HTTPException(status_code=404, detail="провайдер не найден")


@router.post("/llm-providers/{provider_id}/check", response_model=LlmProviderOut)
async def check_provider(provider_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """Проверить лимит провайдера его ТЕКУЩЕЙ моделью (лёгкий запрос) и вернуть свежий статус."""
    from ...quota_monitor import check_provider as do_check

    p = await session.get(LlmProvider, provider_id)
    if p is None:
        raise HTTPException(status_code=404, detail="провайдер не найден")
    if (p.category or "chat") != "chat":
        raise HTTPException(status_code=422, detail="проверка доступна только для чат-провайдеров")
    await do_check(provider_id)
    await session.refresh(p)
    return svc.to_out(p)


@router.post("/llm-providers/{provider_id}/test", response_model=LlmProviderTestOut)
async def test_provider(provider_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """Живой тест: минимальный chat-запрос НАПРЯМУЮ провайдеру (не через прокси-цепочку) —
    возвращает ответ модели и latency; попутно обновляет quota-статус."""
    from ...quota_monitor import test_provider as do_test

    p = await session.get(LlmProvider, provider_id)
    if p is None:
        raise HTTPException(status_code=404, detail="провайдер не найден")
    if (p.category or "chat") != "chat":
        raise HTTPException(status_code=422, detail="тест доступен только для чат-провайдеров")
    return await do_test(provider_id)


@router.get("/llm-provider-types", response_model=list[ProviderTypeOut])
async def provider_types():
    """Реестр типов провайдеров для формы добавления (порядок = порядок в UI)."""
    return [
        ProviderTypeOut(
            id=t.id, title=t.title, base_url=t.base_url, base_url_editable=t.base_url_editable,
            needs_key=t.needs_key, token_param=t.token_param,
            supports_extra_params=t.supports_extra_params,
        )
        for t in REGISTRY.values()
    ]


async def _models_response(kind: str, base_url: str, api_key: str, category: str = "chat") -> dict:
    """LIVE-листинг моделей ({models, error?}, бесплатные сверху) — для формы добавления (роль до
    сохранения провайдера, кэшировать негде)."""
    if needs_key(kind) and not api_key:
        return {"models": [], "error": "нет ключа"}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            out = await list_models(client, kind=kind, base_url=base_url, api_key=api_key, category=category)
        out.sort(key=lambda x: (not x["free"], x["id"]))  # бесплатные — сверху
        return {"models": out}
    except Exception as e:  # noqa: BLE001
        return {"models": [], "error": str(e)[:200]}


@router.post("/llm-provider-types/{type_id}/models")
async def models_by_type(type_id: str, body: ModelsByTypeIn):
    """Модели по типу+ключу(+base_url)+категории ДО сохранения провайдера — автозагрузка в форме
    добавления. POST, чтобы ключ не попадал в URL/логи."""
    if type_id not in REGISTRY:
        raise HTTPException(status_code=404, detail=f"неизвестный тип провайдера: {type_id}")
    try:
        base_url = _clean_base_url(resolve_base_url(type_id, body.base_url))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return await _models_response(type_id, base_url, body.api_key, body.category)


@router.get("/llm-providers/{provider_id}/models")
async def provider_models(provider_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """Модели провайдера ИЗ КЭША БД (без сети) — мгновенная отрисовка при открытии модалки.
    Свежесть держит фоновый refresh (POST .../models/refresh)."""
    p = await session.get(LlmProvider, provider_id)
    if p is None:
        raise HTTPException(status_code=404, detail="провайдер не найден")
    return {"models": p.models_cache or [], "error": (p.models_error or None),
            "fetched_at": p.models_fetched_at}


@router.post("/llm-providers/{provider_id}/models/refresh")
async def refresh_models(provider_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """Обновить кэш моделей провайдера (живой запрос) и вернуть свежий список. Фронт зовёт при
    открытии модалки: GET отдаёт кэш мгновенно, этот POST освежает в фоне."""
    p = await session.get(LlmProvider, provider_id)
    if p is None:
        raise HTTPException(status_code=404, detail="провайдер не найден")
    await refresh_provider_models(provider_id)
    await session.refresh(p)
    return {"models": p.models_cache or [], "error": (p.models_error or None),
            "fetched_at": p.models_fetched_at}


@router.post("/llm-providers/{provider_id}/clone", response_model=LlmProviderOut, status_code=201)
async def clone_provider(
    provider_id: uuid.UUID, body: ProviderCloneIn, session: AsyncSession = Depends(get_session)
):
    """«Импорт из категории»: клонировать провайдера (со всеми кредами) в другую категорию.
    Клон без модели и выключен — включить нельзя, пока не выбрана модель."""
    p = await svc.clone_provider(session, provider_id, body.category)
    if p is None:
        raise HTTPException(status_code=404, detail="провайдер не найден")
    schedule_models_refresh(p.id)  # прогреть кэш моделей целевой категории
    return svc.to_out(p)


@router.get("/agent-config", response_model=AgentConfig)
async def agent_config(session: AsyncSession = Depends(get_session)):
    """Внутренний контракт для синк-цикла hermes: resolved primary + фолбэки С КЛЮЧАМИ + revision.
    Не для UI (отдаёт сырые ключи) — только backend↔hermes во внутренней сети compose."""
    return svc.build_agent_config(await svc.list_providers(session))
