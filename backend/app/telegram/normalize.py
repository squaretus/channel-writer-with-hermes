"""Pure helpers: нормализация, стабильный content-hash, ссылки на сообщения, окно времени.

Без I/O и импортов Telethon — полностью unit-тестируемо. Границей системы (Telethon)
владеют ``listener.py`` / ``telegram_reader.py``.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from urllib.parse import urlparse

_WS = re.compile(r"\s+")

_TG_HOSTS = {"t.me", "telegram.me", "telegram.dog", "telesco.pe"}


def is_telegram_url(url: str | None) -> bool:
    """Ссылка ведёт на телеграм-пост (не на внешнюю статью). Такие НЕ читаем через read_url и
    НЕ ставим в «Источник»: это чужой канал-репост, а не первоисточник. Реальный источник ищем web_search."""
    if not url:
        return False
    raw = url.strip()
    if "://" not in raw:  # бессхемная ссылка (t.me/…) → урл-парсер иначе кладёт хост в path
        raw = "//" + raw
    host = urlparse(raw).netloc.lower()
    host = host.split("@")[-1].split(":")[0]  # отбросить креды/порт
    return host in _TG_HOSTS or host.endswith(".t.me")

# Рекламные маркеры. STRONG — любой → реклама (юр. токены/лейблы РФ). SOFT — 2+ → реклама (CTA-язык).
_AD_STRONG = re.compile(
    r"\berid\b|erid[:=]|на правах рекламы|рекламодател|партн[её]рск\w* материал"
    r"|#реклама|промокод|по промокоду|условия акции|при поддержке", re.IGNORECASE)
_AD_SOFT = re.compile(
    r"регистрируйтесь|зарегистрируйтесь|оставьте заявку|оставить заявку|запишись|запишитесь|закажи\w*"
    r"|переход(?:и|ите) по|по ссылке ниже|успей(?:те)?|попробуй(?:те)? (?:наш|бесплатно)"
    r"|скидк\w+|бесплатный вебинар|приходите (?:посмотреть|на)|мы (?:запустили|как раз|только что)"
    r"|наш\w* (?:продукт|сервис|платформ\w*|облак\w*)|подпишись на|переходи в бот|попробовать\b", re.IGNORECASE)


# CTA-одобрения из approval-флоу («Ответь "да" для публикации…») — это инструкция ДЛЯ ЛИЧКИ владельца,
# в канал попасть НЕ должна. Срезаем такие хвостовые строки перед save_draft/publish.
_APPROVAL_LINE = re.compile(
    r"(ответ|напиш|отправ)\w*\s*[«\"']?\s*да\b.*(публикац|правк)"
    r"|для публикации.*(правк|да)"
    r"|жду\s+апрув\w*"
    r"|напиши(те)? правки", re.IGNORECASE)


def strip_publish_meta(text: str | None) -> str:
    """Убрать хвостовые служебные строки approval-флоу (CTA «Ответь да для публикации…») из текста поста.
    Гард против утечки инструкции одобрения в публичный канал; сам пост (заголовок…тело…Источник) не трогает."""
    if not text:
        return ""
    lines = text.rstrip().split("\n")
    while lines:
        last = lines[-1].strip()
        if not last or _APPROVAL_LINE.search(last):
            lines.pop()
            continue
        break
    return "\n".join(lines).rstrip()


# Строка «Источник: <url>» — для проверки владельцем (личка/черновик), в ПУБЛИЧНЫЙ канал не идёт.
_SOURCE_LINE = re.compile(r"^\s*(источник|source|первоисточник|ссылка на источник)\s*[:：]", re.IGNORECASE)
_MULTI_BLANK = re.compile(r"\n{3,}")


def strip_for_channel(text: str | None) -> str:
    """Текст поста именно для ПУБЛИКАЦИИ в канал: убирает служебный CTA-хвост одобрения И строку «Источник»
    (владельцу источник показываем для проверки грунтинга, в публичный канал — нет). Сам пост не меняет."""
    body = strip_publish_meta(text)
    if not body:
        return ""
    lines = [ln for ln in body.split("\n") if not _SOURCE_LINE.match(ln)]
    return _MULTI_BLANK.sub("\n\n", "\n".join(lines)).strip()


def parse_channel_message_id(ref: str | int | None) -> int | None:
    """Вытащить message_id поста из ссылки на канал (`t.me/<name>/<id>`, `t.me/c/<internal>/<id>`) или из
    числа. Берём последний числовой сегмент пути. Не распознали → None. Удаляем всегда из СВОЕГО канала."""
    if ref is None:
        return None
    s = str(ref).strip()
    if s.isdigit():
        return int(s)
    path = urlparse(s if "://" in s else "//" + s).path
    for seg in reversed([p for p in path.split("/") if p]):
        if seg.isdigit():
            return int(seg)
    return None


def is_ad(title: str | None, text: str | None) -> bool:
    """Похоже ли на рекламу/промо (а не новость). STRONG-маркер → да; иначе 2+ SOFT-фразы → да.
    Цель — не пропустить рекламу к агенту (get_pending), а не идеальная классификация."""
    blob = f"{title or ''}\n{text or ''}"
    if _AD_STRONG.search(blob):
        return True
    return sum(1 for _ in _AD_SOFT.finditer(blob)) >= 2


def normalize_text(value: str | None) -> str:
    """Схлопнуть пробелы, обрезать края, привести к нижнему регистру. Основа дедуп-хеша."""
    return _WS.sub(" ", (value or "").strip()).lower()


def content_hash(*parts: str | None) -> str:
    """Стабильный SHA-1 по нормализованным частям. Одна новость → один хеш между прогонами."""
    joined = "|".join(normalize_text(p) for p in parts)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()


def message_url(username: str | None, channel_id: int | str, message_id: int) -> str:
    """Публичная ``t.me``-ссылка на сообщение канала.

    С username — ``t.me/<username>/<id>``; без username — ``t.me/c/<internal_id>/<id>``
    (internal id = marked id без префикса -100).
    """
    if username:
        return f"https://t.me/{username}/{message_id}"
    cid = str(channel_id)
    if cid.startswith("-100"):
        cid = cid[4:]
    cid = cid.lstrip("-")
    return f"https://t.me/c/{cid}/{message_id}"


def derive_title(text: str | None, fallback: str) -> str:
    """Первая непустая строка, обрезанная. Для медиа без подписи — название канала."""
    for line in (text or "").splitlines():
        line = line.strip()
        if line:
            return line[:120]
    return fallback


def build_item(
    *,
    message_id: int,
    text: str | None,
    channel_title: str,
    username: str | None,
    channel_id: int | str,
    published_at: str,
    title: str | None = None,
) -> dict:
    """Нормализовать одно сообщение Telegram в общую схему элемента.

    Схема (``title``/``text``/``url``/``source``/``published_at``/``hash``) общая для
    всех источников платформы.
    """
    url = message_url(username, channel_id, message_id)
    body = text or ""
    ttl = title or derive_title(body, channel_title)
    return {
        "id": f"tg:{channel_id}:{message_id}",
        "source": f"tg:{username or channel_id}",
        "channel_title": channel_title,
        "title": ttl,
        "text": body,
        "url": url,
        "published_at": published_at,
        "hash": content_hash(ttl, body, url),
    }


def is_within_window(message_date: datetime, cutoff: datetime) -> bool:
    """True пока сообщение новее (или равно) cutoff.

    ``iter_messages`` идёт newest→oldest, поэтому caller делает break на первом ``False``.
    Обе даты — timezone-aware (Telethon отдаёт UTC).
    """
    return message_date >= cutoff
