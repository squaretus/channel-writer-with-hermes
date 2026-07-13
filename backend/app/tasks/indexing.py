"""Фоновый индексатор новостей в Qdrant (периодический скан, отдельный воркер-контейнер).

pending-новость → 1 вектор из заголовка (kind=title); posted-новость → чанки полного текста
(kind=chunk, при переиндексе из pending сначала удаляем старую title-точку). Размерность коллекции —
из фактического вектора («проба»). Нет embedding-провайдера / Qdrant выключен → прогон skipped (без
падений; бэкфилл на следующем скане). История — таблица indexing_runs (вкладка «Индексация»).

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
from app.services.chunking import chunk_text
from app.tasks import task_app


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _index_batch(
    session: AsyncSession, *, embed, provider_type: str, model: str,
    ensure_collection, upsert, delete_by_message, batch: int = 50,
) -> dict:
    """Проиндексировать батч новостей. Инъекция I/O:
    embed(list[str])->list[list[float]], ensure_collection(name,dims), upsert(name,points),
    delete_by_message(name,message_id). Возвращает счётчики + collection/dims."""
    rows = await messages_svc.list_to_index(session, limit=batch)
    counters = {"messages_indexed": 0, "posted_reindexed": 0, "chunks": 0,
                "collection": None, "dims": None}
    if not rows:
        return counters

    collection: str | None = None
    for m in rows:
        if m.status == "posted":
            texts = chunk_text(m.text)
            kind = "chunk"
        else:
            texts = [(m.title or m.text or "").strip()[:500]]
            kind = "title"
        texts = [t for t in texts if t]

        vectors = await embed(texts) if texts else []
        if vectors and vectors[0]:
            dims = len(vectors[0])
            if collection is None:
                collection = vector_store.collection_name(provider_type, model, dims)
                await ensure_collection(collection, dims=dims)  # ensure_collection — keyword-only dims
                counters["collection"] = collection
                counters["dims"] = dims
            # переиндекс posted, ранее залитого как pending-title → снять старую точку
            if m.status == "posted" and m.embedded_status == "pending":
                await delete_by_message(collection, m.id)
            points = [
                vector_store.make_point(message_id=m.id, status=m.status, kind=kind,
                                        chunk_index=i, vector=v)
                for i, v in enumerate(vectors) if v
            ]
            await upsert(collection, points)
            counters["chunks"] += len(points)

        # помечаем даже пустые (нет текста) — чтобы не гонять их каждый скан
        m.embedded_at = _now()
        m.embedded_status = m.status
        m.embed_model = model
        if m.status == "posted":
            counters["posted_reindexed"] += 1
        else:
            counters["messages_indexed"] += 1

    await session.commit()
    return counters


async def _last_run_status(session: AsyncSession) -> str | None:
    return (
        await session.execute(
            select(IndexingRun.status).order_by(IndexingRun.started_at.desc()).limit(1)
        )
    ).scalar_one_or_none()


async def _skip(session: AsyncSession, backlog: int, reason: str) -> None:
    """Ожидаемая деградация (нет провайдера / Qdrant недоступен) → одна строка skipped за «сухую»
    серию (дедуп по последнему статусу), а не error каждую минуту."""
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


async def run_index_cycle() -> None:
    """Один прогон скана (продовая обвязка). Ничего индексировать — тихо выходим (историю не сорим).
    Есть бэклог, но нет провайдера / Qdrant недоступен — пишем skipped (не чаще раза за «сухую» серию).
    Ошибка embed/Qdrant уже В ПРОЦЕССЕ батча (health-check прошёл) → error."""
    async with SessionLocal() as session:
        backlog = await messages_svc.count_to_index(session)
        if backlog == 0:
            return

        provider = await embeddings.get_embedding_provider(session)
        if provider is None:
            return await _skip(session, backlog, "нет embedding-провайдера")
        if not await _qdrant_reachable():
            return await _skip(session, backlog, "Qdrant недоступен")

        # started_at ЯВНО (не server_default = время commit'а): иначе finished_at (Python, до вставки)
        # оказывается РАНЬШЕ started_at (DB now при коммите) → отрицательная длительность в UI.
        run = IndexingRun(status="ok", backlog_before=backlog, model=provider.model, started_at=_now())
        try:
            async with httpx.AsyncClient() as client:
                async def embed(texts):
                    return await embeddings.embed_texts(client, provider, texts)

                res = await _index_batch(
                    session, embed=embed, provider_type=provider.provider_type,
                    model=provider.model, ensure_collection=vector_store.ensure_collection,
                    upsert=vector_store.upsert, delete_by_message=vector_store.delete_by_message,
                    batch=settings.index_batch_size,
                )
            run.messages_indexed = res["messages_indexed"]
            run.posted_reindexed = res["posted_reindexed"]
            run.chunks = res["chunks"]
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
    """Раз в минуту индексируем батч непроиндексированных новостей (Procrastinate periodic)."""
    await run_index_cycle()
