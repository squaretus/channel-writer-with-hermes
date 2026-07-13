"""Qdrant для RAG-поиска новостей. Коллекция — на (provider_type, model, dims): имя детерминировано,
размерность фиксирована моделью (разные embedding-модели → разные коллекции; поиск идёт в коллекции
ТЕКУЩЕЙ модели, остальное закрывает ilike-фолбэк). Паттерн — rag_bot/qdrant_service.

Адрес фиксирован compose-сетью (`qdrant:6333`) — все контейнеры рядом; недоступность (native-dev/
тесты без контейнера) деградирует через try/except → поиск на ilike. Клиент — singleton."""
from __future__ import annotations

import re
import uuid

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    PayloadSchemaType,
    PointStruct,
    ScoredPoint,
    VectorParams,
)

_QDRANT_HOST = "qdrant"  # имя сервиса в compose-сети
_QDRANT_PORT = 6333

_client: AsyncQdrantClient | None = None
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def get_client() -> AsyncQdrantClient:
    global _client
    if _client is None:
        _client = AsyncQdrantClient(host=_QDRANT_HOST, port=_QDRANT_PORT)
    return _client


def _slug(text: str) -> str:
    return _SLUG_RE.sub("_", (text or "").lower()).strip("_") or "default"


def collection_name(provider_type: str, model: str, dims: int) -> str:
    """Детерминированное имя коллекции под embedding-интеграцию (dims в имени → размерность фиксирована)."""
    return f"news__{_slug(provider_type)}__{_slug(model)}__{int(dims)}"


async def ensure_collection(name: str, *, dims: int) -> None:
    """Идемпотентно создать коллекцию (COSINE) + payload-индекс по status. Если существует с другой
    размерностью — ошибка (значит имя-схема сломана)."""
    client = get_client()
    try:
        info = await client.get_collection(name)
        existing = info.config.params.vectors.size
        if existing != dims:
            raise RuntimeError(f"коллекция {name!r} уже есть с dim={existing}, просят dim={dims}")
        return
    except RuntimeError:
        raise
    except Exception:
        pass
    await client.create_collection(
        collection_name=name,
        vectors_config=VectorParams(size=dims, distance=Distance.COSINE),
    )
    try:
        await client.create_payload_index(
            collection_name=name, field_name="status", field_schema=PayloadSchemaType.KEYWORD
        )
    except Exception:
        pass


def make_point(*, message_id: uuid.UUID, status: str, kind: str, chunk_index: int,
               vector: list[float]) -> PointStruct:
    """Точка Qdrant: id уникален (uuid4), в payload — message_id/status/kind/chunk_index."""
    return PointStruct(
        id=str(uuid.uuid4()),
        vector=vector,
        payload={
            "message_id": str(message_id),
            "status": status,
            "kind": kind,  # title | chunk
            "chunk_index": chunk_index,
        },
    )


async def upsert(name: str, points: list[PointStruct]) -> None:
    if points:
        await get_client().upsert(collection_name=name, points=points)


async def delete_by_message(name: str, message_id: uuid.UUID) -> None:
    """Удалить все точки новости (для переиндекса pending-title → posted-chunks)."""
    await get_client().delete(
        collection_name=name,
        points_selector=Filter(
            must=[FieldCondition(key="message_id", match=MatchAny(any=[str(message_id)]))]
        ),
    )


async def search(name: str, vector: list[float], *, statuses: list[str], limit: int = 10,
                 score_threshold: float = 0.3) -> list[ScoredPoint]:
    """Ближайшие точки в коллекции с фильтром по статусу. Коллекции нет / Qdrant недоступен → пусто
    (вызывающий уходит на ilike). qdrant-client 1.14+: `query_points` (старый `search` удалён)."""
    try:
        resp = await get_client().query_points(
            collection_name=name,
            query=vector,
            limit=limit,
            score_threshold=score_threshold,
            query_filter=Filter(must=[FieldCondition(key="status", match=MatchAny(any=statuses))]),
            with_payload=True,
        )
        return list(resp.points)
    except Exception:
        return []
