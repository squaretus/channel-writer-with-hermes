"""ЧИСТАЯ логика (без сети): сырое письмо → поля строки ``mail_messages``.

Здесь нет ни соединений, ни обращений к БД — модуль импортируется и работает без сети, как
``telegram/normalize.py``. Всё, что связано с IMAP, живёт в ``client.py``."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

_ONE_CLICK = re.compile(r"one-?click", re.IGNORECASE)
_URL_IN_BRACKETS = re.compile(r"<\s*(https?://[^>]+)\s*>")
_MAILTO_IN_BRACKETS = re.compile(r"<\s*mailto:([^>]+)\s*>")
_TAGS = re.compile(r"<[^>]+>")
_SCRIPTS = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE)
_SPACES = re.compile(r"\s+")

BODY_LIMIT = 40000


def content_hash(message_id: str, subject: str, date_sent: datetime | None) -> str:
    """Устойчивый ключ «та же ЗАПИСЬ» — та же идея, что ``content_hash`` у новостей.

    Основа — ``Message-ID``: он глобально уникален по RFC 5322. Тема и дата добавлены как страховка
    для писем без Message-ID. Одно письмо, видимое у Gmail и в папке, и во «Всех письмах», даёт
    один hash, поэтому UNIQUE + ON CONFLICT DO NOTHING снимает дубли сам."""
    raw = f"{message_id}|{subject}|{date_sent.isoformat() if date_sent else ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def unsubscribe(
    list_unsubscribe: str, list_unsubscribe_post: str
) -> tuple[str | None, str | None, bool]:
    """``(url, mailto, one_click)``. ``one_click`` — только при явном заголовке RFC 8058."""
    url = None
    mailto = None
    match = _URL_IN_BRACKETS.search(list_unsubscribe or "")
    if match:
        url = match.group(1).strip()
    match = _MAILTO_IN_BRACKETS.search(list_unsubscribe or "")
    if match:
        mailto = match.group(1).strip()
    return url, mailto, bool(_ONE_CLICK.search(list_unsubscribe_post or ""))


def stream_key(list_id: str, from_addr: str) -> str:
    """Ключ потока: рассылка опознаётся по List-ID, человек — по адресу.

    Из List-ID берём только идентификатор в угловых скобках: по RFC 2919 заголовок выглядит как
    ``"Что-то понятное" <news.example.com>``, и если тащить его целиком, то смена display-name у
    отправителя расщепит один поток на два."""
    raw = (list_id or "").strip()
    match = re.search(r"<([^>]+)>", raw)
    if match:
        return match.group(1).strip().lower()
    return raw.lower() or (from_addr or "").strip().lower()


def thread_key(references: list[str], in_reply_to: str, message_id: str) -> str:
    """Корень переписки.

    Первый элемент ``References`` — самое старое письмо цепочки по RFC 5322; если его нет, берём
    ``In-Reply-To``, а для письма, начинающего цепочку, — собственный ``Message-ID``. Так все письма
    одной переписки получают одинаковый ключ без рекурсивной сборки дерева."""
    if references:
        return references[0][:400]
    if in_reply_to:
        return in_reply_to[:400]
    return (message_id or "")[:400]


def body_text(text: str, html: str) -> str:
    """Plaintext-часть, иначе HTML без тегов. Режем: письма бывают чудовищного размера."""
    if text and text.strip():
        return text.strip()[:BODY_LIMIT]
    if not html:
        return ""
    stripped = _SCRIPTS.sub(" ", html)
    stripped = _TAGS.sub(" ", stripped)
    return _SPACES.sub(" ", stripped).strip()[:BODY_LIMIT]


def _header(headers: dict, name: str) -> str:
    value = headers.get(name)
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else ""
    return str(value or "")


def envelope_fields(msg, *, account_id, folder: str, role: str) -> dict:
    """Сырое письмо → dict полей для INSERT.

    Вложения берём только метаданными (имя, тип, размер) — ничего не скачиваем."""
    headers = {k.lower(): v for k, v in (msg.headers or {}).items()}

    date_sent = msg.date
    if date_sent is not None and date_sent.tzinfo is None:
        date_sent = date_sent.replace(tzinfo=timezone.utc)

    list_id = _header(headers, "list-id")
    unsub_url, unsub_mailto, one_click = unsubscribe(
        _header(headers, "list-unsubscribe"), _header(headers, "list-unsubscribe-post")
    )
    subject = (msg.subject or "")[:500]
    message_id = _header(headers, "message-id") or f"uid:{msg.uid}"
    refs = [r for r in _header(headers, "references").split() if r][:50]
    reply_to = _header(headers, "in-reply-to")[:400]
    from_addr = (msg.from_ or "")[:320]

    return {
        "account_id": account_id,
        "folder": folder,
        "folder_role": role,
        "uid": str(msg.uid),
        "message_id": message_id[:400],
        "in_reply_to": reply_to,
        "references": refs,
        "thread_key": thread_key(refs, reply_to, message_id),
        "from_addr": from_addr,
        "from_name": ((msg.from_values.name if msg.from_values else "") or "")[:200],
        "to_addrs": list(msg.to or [])[:50],
        "subject": subject,
        "date_sent": date_sent,
        "snippet": (msg.text or "")[:500].strip(),
        "has_attachments": bool(msg.attachments),
        "attachments": [
            {"name": a.filename, "type": a.content_type, "size": a.size}
            for a in (msg.attachments or [])
        ][:30],
        "list_id": list_id[:200],
        "list_unsubscribe": (unsub_url or "")[:1000] or None,
        "list_unsubscribe_mailto": (unsub_mailto or "")[:320] or None,
        "one_click": one_click,
        "seen": "\\Seen" in (msg.flags or ()),
        "size_bytes": int(msg.size or 0),
        "stream_key": stream_key(list_id, from_addr),
        "hash": content_hash(message_id, subject, date_sent),
    }
