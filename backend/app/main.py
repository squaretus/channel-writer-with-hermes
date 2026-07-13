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
from .config import settings
from .database import SessionLocal
from .services.supervisor import Supervisor
from .tasks.archiver import run_archiver
from .tasks.provider_retry import run_provider_retry
from .tasks.rss_poller import run_poller
from .services.accounts import get_or_seed_default
from .services.feeds import seed_default_feeds
from .services.llm_providers import seed_default_providers


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with SessionLocal() as session:
        await get_or_seed_default(
            session,
            label=settings.account_label,
            bundle_dir=settings.bundle_dir,
            account_ref=settings.account_id,
            use_proxy=settings.use_proxy,
            proxy_type=settings.proxy_type,
        )
        await seed_default_providers(session)
        await seed_default_feeds(session)
    poller = Supervisor(run_poller, "rss-poller")
    archiver = Supervisor(run_archiver, "archiver")
    provider_retry = Supervisor(run_provider_retry, "provider-retry")
    try:
        yield
    finally:
        await asyncio.gather(poller.stop(), archiver.stop(), provider_retry.stop())


app = FastAPI(title="telegram-channel backend", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_v1_router)
app.include_router(llm_proxy_router)

os.makedirs(settings.bundles_dir, exist_ok=True)

os.makedirs(settings.media_dir, exist_ok=True)
app.mount("/api/v1/media", StaticFiles(directory=settings.media_dir), name="media")
