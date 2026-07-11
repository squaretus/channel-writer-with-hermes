"""CRUD LLM-провайдеров + сборка runtime-конфига (primary + фолбэки) для синк-цикла hermes."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.llm_provider import LlmProvider
from ..schemas.llm_provider import (
    AgentConfig,
    LlmProviderCreate,
    LlmProviderOut,
    LlmProviderUpdate,
    ProviderRuntime,
)
from .provider_types import needs_key


def _has_key(p: LlmProvider) -> bool:
    """Ключ есть ИЛИ типу он не нужен (Ollama) — общий критерий для цепочки и ролей."""
    return bool(p.api_key) or not needs_key(p.provider_type)


def to_out(
    p: LlmProvider, role: str | None = None, role_index: int | None = None
) -> LlmProviderOut:
    return LlmProviderOut(
        id=p.id, label=p.label, base_url=p.base_url, model=p.model,
        provider_type=p.provider_type, category=(p.category or "chat"), extra_params=p.extra_params or {},
        max_tokens=p.max_tokens, position=p.position, enabled=p.enabled,
        created_at=p.created_at, models_fetched_at=p.models_fetched_at,
        api_key_set=bool(p.api_key),
        api_key_head=(p.api_key[:8] if p.api_key else ""),
        reasoning_effort=p.reasoning_effort,
        role=role, role_index=role_index,
        status=p.status, status_detail=p.status_detail, cooldown_until=p.cooldown_until,
        remaining_requests=p.remaining_requests, remaining_tokens=p.remaining_tokens,
        limit_requests=p.limit_requests, limit_tokens=p.limit_tokens,
        checked_at=p.checked_at, monitor_enabled=p.monitor_enabled,
    )


async def list_providers(session: AsyncSession) -> list[LlmProvider]:
    rows = await session.execute(select(LlmProvider).order_by(LlmProvider.position, LlmProvider.created_at))
    return list(rows.scalars())


# Пресеты провайдеров для сида — БЕЗ ключей (ключи владелец вставляет в админке).
_SEED = [
    ("Gemini", "gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-flash-latest", None, 0),
    ("OpenRouter", "openrouter", "https://openrouter.ai/api/v1", "qwen/qwen3-next-80b-a3b-instruct:free", None, 1),
    ("Groq", "groq", "https://api.groq.com/openai/v1", "meta-llama/llama-4-scout-17b-16e-instruct", 2048, 2),
]


async def seed_default_providers(session: AsyncSession) -> None:
    """Идемпотентно: если провайдеров нет — завести 3 пресета (Gemini/OpenRouter/Groq) без ключей.
    Владелец включает нужный и вставляет ключ в админке."""
    existing = await session.execute(select(LlmProvider.id).limit(1))
    if existing.first() is not None:
        return
    for label, provider_type, base_url, model, max_tokens, pos in _SEED:
        session.add(LlmProvider(
            label=label, provider_type=provider_type, base_url=base_url, model=model,
            max_tokens=max_tokens, position=pos, api_key="", enabled=True,
        ))
    await session.commit()


async def create_provider(session: AsyncSession, body: LlmProviderCreate) -> LlmProvider:
    """Позицию назначает СЕРВЕР: новый провайдер — в конец цепочки СВОЕЙ категории (max+1). Клиент
    position не шлёт. base_url уже отрезолвлен схемой по типу (fixed-тип игнорирует клиентское значение)."""
    max_pos = (await session.execute(
        select(func.max(LlmProvider.position)).where(LlmProvider.category == body.category)
    )).scalar_one_or_none()
    p = LlmProvider(
        label=body.label, provider_type=body.provider_type, category=body.category,
        base_url=body.base_url, api_key=body.api_key, model=body.model, extra_params=body.extra_params,
        max_tokens=body.max_tokens, enabled=body.enabled,
        position=0 if max_pos is None else max_pos + 1,
    )
    session.add(p)
    await session.commit()
    await session.refresh(p)
    return p


async def move_provider(
    session: AsyncSession, provider_id: uuid.UUID, direction: str
) -> list[LlmProvider] | None:
    """Атомарный сдвиг провайдера в цепочке на одну позицию (up/down) одним commit'ом.

    Свап и пересеквенс позиций 0..n-1 идут ВНУТРИ КАТЕГОРИИ провайдера (чат-строка не свапается с
    эмбеддинг-соседом по глобальной позиции). Позиции между категориями могут дублироваться — безопасно,
    т.к. все потребители фильтруют по категории до сортировки. Край — no-op. None — не найден.
    Возвращает весь список в новом порядке.
    """
    providers = await list_providers(session)
    target = next((p for p in providers if p.id == provider_id), None)
    if target is None:
        return None
    same = sorted((p for p in providers if p.category == target.category), key=lambda p: p.position)
    idx = same.index(target)
    j = idx + (-1 if direction == "up" else 1)
    if 0 <= j < len(same):
        same[idx], same[j] = same[j], same[idx]
    for pos, p in enumerate(same):
        p.position = pos
    await session.commit()
    # Полный список в новом порядке: по категории, внутри — по (пересеквенированной) позиции.
    return sorted(providers, key=lambda p: ((p.category or ""), p.position))


async def clone_provider(
    session: AsyncSession, provider_id: uuid.UUID, category: str
) -> LlmProvider | None:
    """«Импорт из категории»: копирует провайдера (со всеми кредами) в другую категорию новой строкой.
    Модель НЕ переносится (у чата и эмбеддинга разные модели) → клон `model=""` и `enabled=False`
    (включить нельзя, пока не выбрана модель). Позиция — хвост целевой категории. None — источник не найден.
    """
    src = await session.get(LlmProvider, provider_id)
    if src is None:
        return None
    max_pos = (await session.execute(
        select(func.max(LlmProvider.position)).where(LlmProvider.category == category)
    )).scalar_one_or_none()
    suffix = " · embedding" if category == "embedding" else " · chat"
    p = LlmProvider(
        label=(src.label + suffix)[:100], provider_type=src.provider_type, category=category,
        base_url=src.base_url, api_key=src.api_key, model="", max_tokens=src.max_tokens,
        extra_params=src.extra_params, reasoning_effort=src.reasoning_effort, enabled=False,
        position=0 if max_pos is None else max_pos + 1,
    )
    session.add(p)
    await session.commit()
    await session.refresh(p)
    return p


async def update_provider(
    session: AsyncSession, provider_id: uuid.UUID, body: LlmProviderUpdate
) -> LlmProvider | None:
    """ValueError — правка, запрещённая ТИПОМ провайдера (роут отдаёт 422):
    base_url у fixed-типа фиксирован реестром; extra_params — только у openai_compat."""
    from .provider_types import REGISTRY, supports_extra_params

    p = await session.get(LlmProvider, provider_id)
    if p is None:
        return None
    data = body.model_dump(exclude_unset=True)
    t = REGISTRY.get(p.provider_type)
    if "base_url" in data and t is not None and not t.base_url_editable:
        raise ValueError(f"base_url типа {p.provider_type} фиксирован и не редактируется")
    if data.get("extra_params") and not supports_extra_params(p.provider_type):
        raise ValueError("доп-параметры поддерживает только OpenAI-совместимый тип")
    # Нельзя держать провайдера включённым без выбранной модели (актуально для клонов, model="").
    eff_model = data.get("model", p.model)
    eff_enabled = data.get("enabled", p.enabled)
    if eff_enabled and not (eff_model or "").strip():
        raise ValueError("нельзя включить провайдера без выбранной модели")
    for field, value in data.items():
        setattr(p, field, value)
    await session.commit()
    await session.refresh(p)
    return p


async def delete_provider(session: AsyncSession, provider_id: uuid.UUID) -> bool:
    p = await session.get(LlmProvider, provider_id)
    if p is None:
        return False
    await session.delete(p)
    await session.commit()
    return True


def _key_env(base_url: str) -> str:
    """Имя env-ключа по host (как это делает Hermes `_host_derived_api_key`):
    strip api./www., взять предпоследнюю метку → <VENDOR>_API_KEY.
    api.groq.com→GROQ_API_KEY; openrouter.ai→OPENROUTER_API_KEY;
    generativelanguage.googleapis.com→GOOGLEAPIS_API_KEY."""
    from urllib.parse import urlparse

    host = (urlparse(base_url).hostname or "").strip()
    labels = [l for l in host.split(".") if l]
    while labels and labels[0] in ("api", "www"):
        labels.pop(0)
    vendor = labels[-2] if len(labels) >= 2 else (labels[0] if labels else "")
    sanitized = "".join(c if c.isalnum() else "_" for c in vendor).upper()
    return f"{sanitized}_API_KEY" if sanitized else ""


def _runtime(p: LlmProvider) -> ProviderRuntime:
    return ProviderRuntime(
        base_url=p.base_url, api_key=p.api_key, key_env=_key_env(p.base_url),
        model=p.model, max_tokens=p.max_tokens,
    )


def _available(p: LlmProvider, now: datetime) -> bool:
    """Провайдер годен как primary/фолбэк прямо сейчас: не ошибка и не в активном кулдауне."""
    if p.status == "error":
        return False
    if p.cooldown_until is not None and p.cooldown_until > now:
        return False
    return True


def ordered_candidates(providers: list[LlmProvider], now: datetime | None = None) -> list[LlmProvider]:
    """Порядок, в котором llm-прокси РЕАЛЬНО пробует провайдеров: годные (enabled+ключ+base_url+model)
    по position, доступные (не error/кулдаун) — вперёд, остальные — в хвост."""
    now = now or datetime.now(timezone.utc)
    usable = [p for p in providers
              if (p.category or "chat") == "chat" and p.enabled and _has_key(p) and p.base_url and p.model]
    usable.sort(key=lambda p: p.position)  # стабильная сортировка → равные position в порядке добавления
    avail = [p for p in usable if _available(p, now)]
    rest = [p for p in usable if not _available(p, now)]
    return avail + rest


def provider_roles(
    providers: list[LlmProvider], now: datetime | None = None
) -> dict[uuid.UUID, tuple[str, int | None]]:
    """Роль каждого провайдера ДЛЯ UI — из той же логики, что реальный роутинг (ordered_candidates):
    primary — первый в фактическом порядке; fallback + индекс — остальные кандидаты;
    disabled — выключен; no_key — включён, но не хватает ключа/base_url/model."""
    chain = ordered_candidates(providers, now)
    roles: dict[uuid.UUID, tuple[str | None, int | None]] = {
        p.id: ("primary", None) if i == 0 else ("fallback", i) for i, p in enumerate(chain)
    }
    for p in providers:
        if (p.category or "chat") != "chat":
            roles[p.id] = (None, None)  # эмбеддинги вне чат-цепочки — роли нет
        elif p.id not in roles:
            roles[p.id] = ("disabled", None) if not p.enabled else ("no_key", None)
    return roles


def build_agent_config(providers: list[LlmProvider], now: datetime | None = None) -> AgentConfig:
    """QUOTA-AWARE: primary = первый ДОСТУПНЫЙ включённый провайдер с ключом (по position),
    остальные доступные = фолбэки. Провайдеры в кулдауне/ошибке уходят в конец (или отбрасываются).
    Если доступных нет — берём по позиции (хоть попробуем). revision меняется при смене доступности
    → синк переключает primary автоматически.
    """
    now = now or datetime.now(timezone.utc)
    usable = [p for p in providers
              if (p.category or "chat") == "chat" and p.enabled and _has_key(p) and p.base_url and p.model]
    usable.sort(key=lambda p: p.position)  # стабильная сортировка → равные position в порядке добавления
    avail = [p for p in usable if _available(p, now)]
    chain = avail if avail else usable  # все недоступны → пробуем по позиции
    primary = _runtime(chain[0]) if chain else None
    fallbacks = [_runtime(p) for p in chain[1:]]

    payload = json.dumps(
        {
            "primary": primary.model_dump() if primary else None,
            "fallbacks": [f.model_dump() for f in fallbacks],
        },
        sort_keys=True, ensure_ascii=False,
    )
    revision = hashlib.sha256(payload.encode()).hexdigest()[:16]
    return AgentConfig(primary=primary, fallbacks=fallbacks, revision=revision)
