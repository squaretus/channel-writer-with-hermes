"""Read-обзор индексации для вкладки «Индексация»: текущий embedding-провайдер, доступность Qdrant,
бэклог + история прогонов (indexing_runs). Пишет историю сам индексатор (app/tasks/indexing.py)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.indexing_run import IndexingRun
from . import embeddings, vector_store
from . import messages as messages_svc
from . import posts as posts_svc
from .embeddings import model_key


async def indexing_overview(session: AsyncSession, *, runs_limit: int = 50) -> dict:
    provider = await embeddings.get_embedding_provider(session)
    # бэклог — под ТЕКУЩИЙ ключ коллекции (смена модели → все записи снова на переиндекс): новости + посты
    key = model_key(provider) if provider else None
    backlog = (await messages_svc.count_to_index(session, key=key)) + (
        await posts_svc.count_posts_to_index(session, key=key)
    )

    qdrant_ok = False
    try:
        await vector_store.get_client().get_collections()
        qdrant_ok = True
    except Exception:
        qdrant_ok = False

    runs = list(
        (
            await session.execute(
                select(IndexingRun).order_by(IndexingRun.started_at.desc()).limit(runs_limit)
            )
        ).scalars().all()
    )
    last_collection = next((r.collection for r in runs if r.collection), None)

    return {
        "status": {
            "embedding_provider": provider.label if provider else None,
            "embedding_model": provider.model if provider else None,
            "collection": last_collection,
            "qdrant_ok": qdrant_ok,
            "backlog": backlog,
        },
        "runs": runs,
    }
