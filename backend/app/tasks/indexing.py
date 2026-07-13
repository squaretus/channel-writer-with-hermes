"""Фоновый индексатор в Qdrant (периодический скан, отдельный воркер-контейнер). TITLE-ONLY: у новостей
(messages) и постов (posts) векторизуем ТОЛЬКО заголовок — минимум данных/нагрузки на API. Цель — дедуп:
чтобы агент перед черновиком проверял, не предлагал ли уже похожий материал.

Отслеживание — набор `indexed_by` (ключи коллекций provider:model), под которыми у записи есть индекс:
смена модели → новый ключ → переиндекс; смена туда-обратно не дублирует. Нет провайдера / провайдер в
кулдауне / Qdrant недоступен → прогон skipped (без падений). История — таблица indexing_runs.

`_index_batch` — чистая логика с инъекцией embed/ensure/upsert/delete (unit-тест без сети/Qdrant)."""
from __future__ import annotations

from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import SessionLocal
from app.models.indexing_run import IndexingRun
from app.services import embeddings, vector_store
from app.services import messages as messages_svc
from app.services import posts as posts_svc
from app.services.embeddings import model_key
from app.services.llm_providers import provider_available
from app.tasks import task_app


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _index_batch(
    session: AsyncSession, *, embed, provider_type: str, model: str, key: str,
    ensure_collection, upsert, delete_by_object, batch: int = 50,
) -> dict:
    """Проиндексировать заголовки новостей и постов, которым не хватает индекса под `key`. Инъекция I/O:
    embed(list[str])->list[list[float]], ensure_collection(name,dims), upsert(name,points),
    delete_by_object(name,obj_type,obj_id). Возвращает счётчики + collection/dims."""
    msgs = await messages_svc.list_to_index(session, key=key, limit=batch)
    posts = await posts_svc.list_posts_to_index(session, key=key, limit=batch)
    # (obj_type, orm, title) — заголовок непустой (у постов title гарантирован clause'ом)
    items = [("message", m, (m.title or m.text or "").strip()[:300]) for m in msgs]
    items += [("post", p, (p.title or "").strip()[:300]) for p in posts]
    items = [(ot, o, t) for (ot, o, t) in items if t]

    counters = {"messages_indexed": 0, "posts_indexed": 0, "points": 0, "collection": None, "dims": None}
    if not items:
        return counters

    vectors = await embed([t for (_ot, _o, t) in items])
    first = next((v for v in vectors if v), None)
    if first is None:
        return counters  # провайдер вернул пустые вектора — ничего не помечаем, повторим на след. скане

    dims = len(first)
    collection = vector_store.collection_name(provider_type, model, dims)
    await ensure_collection(collection, dims=dims)
    counters["collection"] = collection
    counters["dims"] = dims

    for (obj_type, orm, _title), vec in zip(items, vectors):
        if not vec:
            continue
        await delete_by_object(collection, obj_type, orm.id)  # снять устаревшую точку (идемпотентно)
        await upsert(collection, [vector_store.make_point(obj_type=obj_type, obj_id=orm.id, vector=vec)])
        orm.indexed_by = list(orm.indexed_by or []) + [key]  # ключ в набор (reassign → SQLAlchemy заметит)
        orm.embedded_at = _now()
        counters["points"] += 1
        counters["messages_indexed" if obj_type == "message" else "posts_indexed"] += 1

    await session.commit()
    return counters


async def _last_run_status(session: AsyncSession) -> str | None:
    return (
        await session.execute(
            select(IndexingRun.status).order_by(IndexingRun.started_at.desc()).limit(1)
        )
    ).scalar_one_or_none()


async def _skip(session: AsyncSession, backlog: int, reason: str) -> None:
    """Ожидаемая деградация (нет провайдера / кулдаун / Qdrant недоступен) → одна строка skipped за
    «сухую» серию (дедуп по последнему статусу), а не error каждую минуту."""
    if await _last_run_status(session) == "skipped":
        return
    now = _now()
    session.add(IndexingRun(status="skipped", backlog_before=backlog,
                            started_at=now, finished_at=now, error=reason))
    await session.commit()


async def _qdrant_reachable() -> bool:
    try:
        await vector_store.get_client().get_collections()
        return True
    except Exception:
        return False


async def _backlog(session: AsyncSession, key: str | None) -> int:
    return (await messages_svc.count_to_index(session, key=key)) + (
        await posts_svc.count_posts_to_index(session, key=key)
    )


async def run_index_cycle() -> None:
    """Один прогон скана. Нечего индексировать — тихо выходим. Есть бэклог, но нет провайдера / провайдер
    в кулдауне / Qdrant недоступен — skipped (не чаще раза за «сухую» серию). Ошибка embed/Qdrant уже В
    процессе батча (health-check прошёл) → error."""
    async with SessionLocal() as session:
        # Стабильный основной embedding-провайдер задаёт ключ коллекции → бэклог считаем ПОД ЭТОТ ключ
        # (смена модели → все записи снова «нужно индексировать»; туда-обратно — уже готовые скипаются).
        provider = await embeddings.get_embedding_provider(session)
        key = model_key(provider) if provider else None
        backlog = await _backlog(session, key)
        if backlog == 0:
            return

        if provider is None:
            return await _skip(session, backlog, "нет embedding-провайдера")
        if not provider_available(provider):
            return await _skip(session, backlog, "embedding-провайдер в кулдауне/ошибке")
        if not await _qdrant_reachable():
            return await _skip(session, backlog, "Qdrant недоступен")

        # started_at ЯВНО (не server_default = время commit'а): иначе finished_at (Python, до вставки)
        # оказался бы РАНЬШЕ started_at → отрицательная длительность в UI.
        run = IndexingRun(status="ok", backlog_before=backlog, model=provider.model, started_at=_now())
        try:
            async with httpx.AsyncClient() as client:
                async def embed(texts):
                    return await embeddings.embed_texts(client, provider, texts)

                res = await _index_batch(
                    session, embed=embed, provider_type=provider.provider_type,
                    model=provider.model, key=key, ensure_collection=vector_store.ensure_collection,
                    upsert=vector_store.upsert, delete_by_object=vector_store.delete_by_object,
                    batch=settings.index_batch_size,
                )
            run.messages_indexed = res["messages_indexed"]
            run.posted_reindexed = res["posts_indexed"]  # колонку переиспользуем под «постов проиндексировано»
            run.chunks = res["points"]  # всего точек залито
            run.collection = res["collection"]
        except Exception as e:  # noqa: BLE001 — сбой embed/Qdrant не должен ронять воркер
            run.status = "error"
            run.error = str(e)[:2000]
        run.finished_at = _now()
        session.add(run)
        await session.commit()


@task_app.periodic(cron="* * * * *")
@task_app.task(queueing_lock="index_news")
async def index_news(timestamp: int) -> None:
    """Раз в минуту индексируем заголовки новостей/постов, у которых нет индекса под текущую модель."""
    await run_index_cycle()
