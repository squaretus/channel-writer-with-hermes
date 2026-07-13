"""Фоновый RSS-поллер: тянет включённые ленты, нормализует записи в общую ленту messages.

Граница — httpx (fetch) + feedparser (parse). Чистая нормализация — в services/rss.py (тестируется без сети).
RSS-новости: source_type='rss', account_id=NULL. Картинка записи скачивается в media_dir (как у TG) →
media_path/publish работают единообразно. Дедуп — UNIQUE(messages.hash) + ON CONFLICT DO NOTHING.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import httpx

from .config import settings
from .database import SessionLocal
from .services import feeds as feeds_svc
from .services import messages as messages_svc
from .services import rss
from .services.net_guard import assert_public_url_async


async def _download_image(client: httpx.AsyncClient, url: str, hash8: str) -> list:
    """Скачать картинку записи в media_dir/rss_<hash8>/0.jpg → media-реф как у TG. Ошибка → []."""
    try:
        await assert_public_url_async(url)
        r = await client.get(url, timeout=20, follow_redirects=True)
        if r.status_code != 200 or not r.content:
            return []
        ctype = r.headers.get("content-type", "")
        if "image" not in ctype:
            return []
        d = Path(settings.media_dir) / f"rss_{hash8}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "0.jpg").write_bytes(r.content)
        return [{"type": "photo", "src": f"/api/v1/media/{d.name}/0.jpg"}]
    except Exception:  # noqa: BLE001
        return []


async def poll_feed(client: httpx.AsyncClient, feed) -> int:
    """Опросить одну ленту, сохранить новые записи. Возвращает число добавленных."""
    now = datetime.now(timezone.utc)
    await assert_public_url_async(feed.url)
    resp = await client.get(feed.url, timeout=25, follow_redirects=True)
    resp.raise_for_status()
    parsed = feedparser.parse(resp.content)
    host = rss.feed_host(feed.url)
    feed_title = feed.title or (parsed.feed.get("title") if parsed.feed else "") or host

    added = 0
    async with SessionLocal() as session:
        for entry in parsed.entries[:30]:
            fields, image_url = rss.parse_entry(dict(entry), feed_title=feed_title, host=host, now=now)
            if fields is None:
                continue
            if image_url:
                fields["media"] = await _download_image(client, image_url, fields["hash"][:12])
            new_id = await messages_svc.save_message(session, None, fields)
            if new_id is not None:
                added += 1
    return added


async def _poll_all_once() -> None:
    async with SessionLocal() as session:
        feeds = await feeds_svc.enabled_feeds(session)
    if not feeds:
        return
    async with httpx.AsyncClient(headers={"User-Agent": "tgchan-rss/1.0"}) as client:
        for feed in feeds:
            try:
                added = await poll_feed(client, feed)
                await _mark(feed.id, ok=True)
                if added:
                    print(f"[rss] {feed.url}: +{added}")
            except Exception as e:  # noqa: BLE001
                await _mark(feed.id, ok=False, error=str(e)[:400])
                print(f"[rss] {feed.url}: ошибка {e}")


async def _mark(feed_id, *, ok: bool, error: str = "") -> None:
    from .models.feed import Feed

    async with SessionLocal() as session:
        obj = await session.get(Feed, feed_id)
        if obj is None:
            return
        if ok:
            obj.last_ok_at = datetime.now(timezone.utc)
            obj.last_error = ""
        else:
            obj.last_error = error
        await session.commit()


async def run_poller() -> None:
    """Бесконечный цикл опроса (интервал — settings.rss_poll_interval). Стартует в lifespan backend."""
    interval = settings.rss_poll_interval
    while True:
        try:
            await _poll_all_once()
        except Exception as e:  # noqa: BLE001
            print(f"[rss] цикл: ошибка {e}")
        await asyncio.sleep(interval)
