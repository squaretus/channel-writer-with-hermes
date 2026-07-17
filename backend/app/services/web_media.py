"""Извлечение и безопасное скачивание ведущего изображения веб-статьи.

Картинку для поста ищем в OpenGraph/Twitter-мете прочитанного веб-источника. Скачивание — с полным
SSRF-гардом на исходный URL и КАЖДЫЙ redirect, только растровые форматы по Content-Type И magic
bytes, поточный лимит 8 MB, детерминированный путь ``/media/web_<sha256[:12]>/0.<ext>``."""
from __future__ import annotations

import asyncio
import hashlib
import re
from pathlib import Path
from urllib.parse import urldefrag, urljoin

import httpx

from app.services.net_guard import assert_public_url_async

_UA = "Mozilla/5.0 (compatible; tgchan-reader/1.0)"
_MAX_REDIRECTS = 3

_IMG_META = [
    re.compile(r'<meta[^>]+property=["\']og:image(?::url)?["\'][^>]+content=["\']([^"\']+)["\']', re.IGNORECASE),
    re.compile(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image(?::url)?["\']', re.IGNORECASE),
    re.compile(r'<meta[^>]+name=["\']twitter:image(?::src)?["\'][^>]+content=["\']([^"\']+)["\']', re.IGNORECASE),
    re.compile(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']twitter:image(?::src)?["\']', re.IGNORECASE),
]

_ALLOWED_CTYPES = {"image/jpeg", "image/png", "image/webp"}


def extract_image_url(html: str, page_url: str) -> str | None:
    """Ведущая картинка страницы: og:image, затем twitter:image. Относительный URL резолвится
    к адресу страницы, fragment срезается."""
    for rx in _IMG_META:
        m = rx.search(html or "")
        if m:
            raw = (m.group(1) or "").strip()
            if raw:
                return urljoin(page_url, urldefrag(raw).url)
    return None


def _ext_for(head: bytes) -> str | None:
    """Расширение по magic bytes (JPEG/PNG/WebP). SVG/GIF/HTML → None."""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(head) >= 12 and head[0:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


async def download_article_image(url: str, *, media_dir: str, max_bytes: int = 8_000_000) -> str | None:
    """Скачать картинку в ``/media/web_<sha256[:12]>/0.<ext>`` и вернуть путь. Любая проблема → None.

    SSRF-гард на каждый redirect; максимум 3 redirect; только JPEG/PNG/WebP (Content-Type И magic
    bytes); поток обрывается после 8 MB; повторный URL возвращает готовый файл; файл пишется целиком
    (частичных не остаётся)."""
    if not url:
        return None
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
    target_dir = Path(media_dir) / f"web_{digest}"
    if target_dir.is_dir():
        for existing in sorted(target_dir.glob("0.*")):
            return str(existing)

    try:
        current = url
        data: bytes | None = None
        ctype = ""
        async with httpx.AsyncClient(
            timeout=20, follow_redirects=False, headers={"User-Agent": _UA}
        ) as client:
            for _ in range(_MAX_REDIRECTS + 1):
                await assert_public_url_async(current)
                req = client.build_request("GET", current)
                resp = await client.send(req, stream=True)
                try:
                    if resp.is_redirect:
                        loc = resp.headers.get("location")
                        if not loc:
                            return None
                        current = urljoin(current, loc)
                        continue
                    if resp.status_code != 200:
                        return None
                    ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                    if ctype not in _ALLOWED_CTYPES:
                        return None
                    buf = bytearray()
                    async for chunk in resp.aiter_bytes():
                        buf.extend(chunk)
                        if len(buf) > max_bytes:
                            return None
                    data = bytes(buf)
                    break
                finally:
                    await resp.aclose()
            if data is None:
                return None

        ext = _ext_for(data[:16])
        if ext is None:
            return None
        target = target_dir / f"0.{ext}"
        await asyncio.to_thread(_write_bytes, target, data)
        return str(target)
    except Exception:  # noqa: BLE001
        return None
