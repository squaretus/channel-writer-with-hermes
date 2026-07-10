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
    ProviderMove,
    ProviderTypeOut,
    _clean_base_url,
)
from ...services import llm_providers as svc
from ...services.llm_models import list_models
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
    return svc.to_out(await svc.create_provider(session, body))


@router.patch("/llm-providers/{provider_id}", response_model=LlmProviderOut)
async def update_provider(
    provider_id: uuid.UUID, body: LlmProviderUpdate, session: AsyncSession = Depends(get_session)
):
    try:
        p = await svc.update_provider(session, provider_id, body)
    except ValueError as e:  # запрет типа: base_url у fixed / extra_params у не-generic
        raise HTTPException(status_code=422, detail=str(e))
    if p is None:
        raise HTTPException(status_code=404, detail="провайдер не найден")
    if "model" in body.model_dump(exclude_unset=True):
        # Смена модели → сразу проверить лимит ИМЕННО этой модели (best-effort, ошибку глотаем).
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


async def _models_response(kind: str, base_url: str, api_key: str) -> dict:
    """Общий ответ листинга моделей ({models, error?}, бесплатные сверху) для обоих роутов."""
    if needs_key(kind) and not api_key:
        return {"models": [], "error": "нет ключа"}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            out = await list_models(client, kind=kind, base_url=base_url, api_key=api_key)
        out.sort(key=lambda x: (not x["free"], x["id"]))  # бесплатные — сверху
        return {"models": out}
    except Exception as e:  # noqa: BLE001
        return {"models": [], "error": str(e)[:200]}


@router.post("/llm-provider-types/{type_id}/models")
async def models_by_type(type_id: str, body: ModelsByTypeIn):
    """Модели по типу+ключу(+base_url) ДО сохранения провайдера — автозагрузка в форме добавления.
    POST, чтобы ключ не попадал в URL/логи."""
    if type_id not in REGISTRY:
        raise HTTPException(status_code=404, detail=f"неизвестный тип провайдера: {type_id}")
    try:
        base_url = _clean_base_url(resolve_base_url(type_id, body.base_url))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return await _models_response(type_id, base_url, body.api_key)


@router.get("/llm-providers/{provider_id}/models")
async def provider_models(provider_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """Чат-модели провайдера (с пометкой free), отфильтрованные от не-чатовых."""
    p = await session.get(LlmProvider, provider_id)
    if p is None:
        raise HTTPException(status_code=404, detail="провайдер не найден")
    return await _models_response(p.provider_type, p.base_url, p.api_key)


@router.get("/agent-config", response_model=AgentConfig)
async def agent_config(session: AsyncSession = Depends(get_session)):
    """Внутренний контракт для синк-цикла hermes: resolved primary + фолбэки С КЛЮЧАМИ + revision.
    Не для UI (отдаёт сырые ключи) — только backend↔hermes во внутренней сети compose."""
    return svc.build_agent_config(await svc.list_providers(session))
