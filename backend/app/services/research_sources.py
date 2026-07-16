"""Серверная граница исследованных веб-источников поста.

Модель НЕ передаёт публичные URL в save/publish — она передаёт ``research_refs``, выданные
``read_url`` (квитанции ``ResearchRead``). Backend разрешает их, строго нормализует и сам
формирует immutable snapshot ``Post.research_sources`` + компактный кликабельный footer для
аудитории. Telegram-ссылки источником быть не могут (чужой репост, а не первоисточник)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy.ext.asyncio import AsyncSession

from app.telegram.normalize import is_telegram_url

_ALLOWED_KINDS = {"primary", "independent"}
_MAX_SOURCES = 3
_MAX_TITLE = 120
_REF_MAX_AGE = timedelta(hours=24)

# Трекинг-хвосты, не влияющие на то, какая это статья (см. canonical_url).
_TRACKING_PARAM_PREFIXES = ("utm_",)
_TRACKING_PARAMS = {"fbclid", "gclid", "yclid", "igshid", "mc_cid", "mc_eid", "ref_src", "_hsenc"}


@dataclass
class NormalizeResult:
    sources: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)


@dataclass
class SourceValidationResult:
    sources: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)


def _domain(url: str) -> str:
    host = urlparse(url).netloc.lower().split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def _strip_fragment(url: str) -> str:
    return urlunparse(urlparse(url)._replace(fragment=""))


def _is_tracking_param(key: str) -> bool:
    k = key.lower()
    return k in _TRACKING_PARAMS or k.startswith(_TRACKING_PARAM_PREFIXES)


def canonical_url(url: str) -> str:
    """Канонический ключ статьи для event-дедупа: один материал, пришедший с трекинг-хвостом,
    из amp-зеркала, с www или с якорем, сводится к одной строке. Значимый query (id статьи)
    сохраняется — иначе разные статьи схлопнулись бы в одну."""
    parsed = urlparse((url or "").strip())
    host = parsed.netloc.lower().split("@")[-1].split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.rstrip("/")
    if path.endswith("/amp"):
        path = path[:-4]
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if not _is_tracking_param(k)]
    )
    return urlunparse((parsed.scheme.lower(), host, path, "", query, ""))


def normalize_sources(raw: list[dict]) -> NormalizeResult:
    """Оставить не более трёх валидных публичных источников (один на домен), остальное — в errors.

    Правила: только http/https; без fragment; никаких Telegram-доменов; домен без ``www.``;
    непустой title ≤120 символов; ``kind`` только ``primary|independent``. Структурные ошибки,
    а не молчаливое принятие мусора."""
    result = NormalizeResult()
    seen: set[str] = set()
    for item in raw or []:
        url = (item.get("url") or "").strip()
        title = (item.get("title") or "").strip()
        kind = (item.get("kind") or "").strip()
        if not url:
            result.errors.append({"code": "empty_url", "url": url})
            continue
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            result.errors.append({"code": "invalid_url", "url": url})
            continue
        if is_telegram_url(url):
            result.errors.append({"code": "telegram_source", "url": url})
            continue
        if not title:
            result.errors.append({"code": "empty_title", "url": url})
            continue
        if kind not in _ALLOWED_KINDS:
            result.errors.append({"code": "invalid_kind", "url": url})
            continue
        domain = _domain(url)
        if domain in seen:
            result.errors.append({"code": "duplicate_domain", "url": url})
            continue
        if len(result.sources) >= _MAX_SOURCES:
            result.errors.append({"code": "too_many_sources", "url": url})
            continue
        seen.add(domain)
        result.sources.append({
            "url": _strip_fragment(url),
            "title": title[:_MAX_TITLE].rstrip(),
            "kind": kind,
            "domain": domain,
        })
    return result


def render_source_footer(sources: list[dict]) -> str:
    """Компактная кликабельная строка источников для публичного поста."""
    parts = [f"[{s['title']}]({s['url']})" for s in sources]
    return "Источники: " + " · ".join(parts)


def distinct_domains(sources: list[dict]) -> set[str]:
    return {s.get("domain") or _domain(s["url"]) for s in sources}


async def resolve_research_refs(session: AsyncSession, refs: list[str]) -> SourceValidationResult:
    """Загрузить ``ResearchRead`` по UUID, отклонить отсутствующие/старше 24 часов и вернуть snapshots.

    Первый ref — первичный источник, остальные — независимые подтверждения. Итог прогоняется через
    ``normalize_sources`` (дедуп доменов, запрет Telegram и т.п.)."""
    from app.models.research_read import ResearchRead

    result = SourceValidationResult()
    raw: list[dict] = []
    now = datetime.now(timezone.utc)
    for idx, ref in enumerate(refs or []):
        try:
            ref_id = uuid.UUID(str(ref))
        except (ValueError, TypeError):
            result.errors.append({"code": "invalid_ref", "ref": str(ref)})
            continue
        row = await session.get(ResearchRead, ref_id)
        if row is None:
            result.errors.append({"code": "unknown_ref", "ref": str(ref)})
            continue
        read_at = row.read_at
        if read_at is not None and read_at.tzinfo is None:
            read_at = read_at.replace(tzinfo=timezone.utc)
        if read_at is not None and now - read_at > _REF_MAX_AGE:
            result.errors.append({"code": "stale_ref", "ref": str(ref)})
            continue
        raw.append({
            "url": row.url,
            "title": row.title,
            "kind": "primary" if idx == 0 else "independent",
            "image_url": row.image_url,
            "media_path": row.media_path,
        })
    norm = normalize_sources(raw)
    # перенести image/media из исходных квитанций в итоговые snapshots
    by_url = {_strip_fragment(r["url"]): r for r in raw}
    for s in norm.sources:
        src = by_url.get(s["url"])
        if src:
            s["image_url"] = src.get("image_url")
            s["media_path"] = src.get("media_path")
    result.sources = norm.sources
    result.errors.extend(norm.errors)
    return result
