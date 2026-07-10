"""FastAPI-приложение админ-платформы (Срез 1)."""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api.llm_proxy_router import router as llm_proxy_router
from .api.v1.router import api_v1_router
from .archiver import run_archiver
from .config import settings
from .database import SessionLocal
from .rss_poller import run_poller
from .services.accounts import get_or_seed_default
from .services.feeds import seed_default_feeds
from .services.llm_providers import seed_default_providers


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Идемпотентный сид дефолтного аккаунта (Срез 1 — один аккаунт), чтобы он был в админке.
    async with SessionLocal() as session:
        await get_or_seed_default(
            session,
            label=settings.account_label,
            bundle_dir=settings.bundle_dir,
            account_ref=settings.account_id,
            use_proxy=settings.use_proxy,
            proxy_type=settings.proxy_type,
        )
        # Пресеты LLM-провайдеров (без ключей) — чтобы в админке было что включить и куда вставить ключ.
        await seed_default_providers(session)
        # Пресеты RSS-лент (Hacker News и т.п.) — единая лента источников с TG.
        await seed_default_feeds(session)
    # Фоновый RSS-поллер (ленты → messages). Статус/лимиты провайдеров теперь обновляет сам
    # прокси из реального трафика — активный quota-опрос не нужен.
    poller = asyncio.create_task(run_poller())
    # Архиватор: уводит устаревшие pending → archived (свежая лента чистая, старьё — в архив для ретро).
    archiver = asyncio.create_task(run_archiver())
    try:
        yield
    finally:
        poller.cancel()
        archiver.cancel()


app = FastAPI(title="telegram-channel backend", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_v1_router)
app.include_router(llm_proxy_router)  # OpenAI-совместимый прокси для Hermes (/llmproxy/v1)

# Каталог загруженных бандлов (общий volume с listener) — backend пишет, listener читает.
os.makedirs(settings.bundles_dir, exist_ok=True)

# Скачанные медиа — статикой (общий volume с listener). Каталог должен существовать до mount.
os.makedirs(settings.media_dir, exist_ok=True)
app.mount("/api/v1/media", StaticFiles(directory=settings.media_dir), name="media")
