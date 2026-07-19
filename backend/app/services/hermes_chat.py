"""Читатель страницы «Чаты с агентами»: прямое read-only чтение SQLite state.db
двух физических Hermes-инстансов.

Решение владельца: страница только отображает файл — БЕЗ копии в Postgres и без синка.
Функции синхронные (stdlib sqlite3), роуты зовут их через asyncio.to_thread. Схема state.db —
внутренняя для Hermes v2026.6.5: любая ошибка чтения (файла нет, схема уехала после апгрейда)
деградирует в unavailable-ответ, не в 500.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

_ROLES = ("user", "assistant", "tool")
_SESSION_FIELDS = (
    "id",
    "source",
    "user_id",
    "chat_id",
    "chat_type",
    "display_name",
    "title",
    "model",
    "started_at",
    "ended_at",
    "message_count",
)
_OPTIONAL_SESSION_FIELDS = frozenset({"chat_id", "chat_type", "display_name"})


def _connect(path: str) -> sqlite3.Connection:
    """Read-only коннект к живому WAL-файлу: mode=ro защищает от записи, query_only — в глубину.
    Писатель (hermes) не блокируется; таймаут короткий — это интерактивная админка."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    return con


def _ts(value: float | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromtimestamp(float(value), tz=timezone.utc)


def _parse_tool_calls(raw: str | None) -> list[dict[str, str]]:
    """tool_calls Hermes → компактный список {name, arguments} (arguments — строка JSON,
    фронт показывает её в CodeBlock как есть). Мусор → пустой список."""
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except ValueError:
        return []
    out: list[dict[str, str]] = []
    for item in items if isinstance(items, list) else []:
        fn = item.get("function") if isinstance(item, dict) else None
        if not isinstance(fn, dict):
            continue
        out.append({
            "name": str(fn.get("name") or ""),
            "arguments": str(fn.get("arguments") or ""),
        })
    return out


def _session_projection(con: sqlite3.Connection) -> str | None:
    """Build a safe projection across pinned Hermes state schema variants.

    Only presentation-only fields may be absent. Required session identity/timing fields remain a
    strict contract so a genuinely incompatible database still degrades to ``unavailable``.
    """
    columns = {str(row["name"]) for row in con.execute("PRAGMA table_info(sessions)")}
    required = set(_SESSION_FIELDS) - _OPTIONAL_SESSION_FIELDS
    if not required.issubset(columns):
        return None
    return ", ".join(
        field if field in columns else f"NULL AS {field}" for field in _SESSION_FIELDS
    )


def list_sessions(path: str, limit: int = 100) -> dict[str, Any]:
    """Список сессий для левой панели: свежие сверху (TG-диалог + cron-прогоны)."""
    if not path:
        return {"sessions": [], "unavailable": True}
    try:
        with _connect(path) as con:
            projection = _session_projection(con)
            if projection is None:
                return {"sessions": [], "unavailable": True}
            rows = con.execute(
                f"SELECT {projection} FROM sessions ORDER BY started_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    except (sqlite3.Error, OSError):
        return {"sessions": [], "unavailable": True}
    return {
        "sessions": [
            {
                "id": r["id"],
                "source": r["source"],
                "user_id": r["user_id"],
                "chat_id": r["chat_id"],
                "chat_type": r["chat_type"],
                "display_name": r["display_name"],
                "title": r["title"],
                "model": r["model"],
                "started_at": _ts(r["started_at"]),
                "ended_at": _ts(r["ended_at"]),
                "message_count": r["message_count"] or 0,
            }
            for r in rows
        ],
        "unavailable": False,
    }


def get_messages(
    path: str, session_id: str, before_id: int | None = None, limit: int = 300
) -> dict[str, Any] | None:
    """Хвост сообщений сессии (для «Показать раньше» — курсор before_id).
    None → сессии нет (роут отдаёт 404); ошибка чтения → unavailable."""
    if not path:
        return {"messages": [], "has_more": False, "unavailable": True}
    try:
        with _connect(path) as con:
            known = con.execute(
                "SELECT 1 FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if known is None:
                return None
            placeholders = ",".join("?" for _ in _ROLES)
            sql = (
                "SELECT id, role, content, tool_name, tool_calls, reasoning, reasoning_content,"
                " timestamp, platform_message_id, finish_reason"
                f" FROM messages WHERE session_id = ? AND role IN ({placeholders})"
            )
            args: list[Any] = [session_id, *_ROLES]
            if before_id is not None:
                sql += " AND id < ?"
                args.append(before_id)
            sql += " ORDER BY id DESC LIMIT ?"
            args.append(limit + 1)
            rows = con.execute(sql, args).fetchall()
    except (sqlite3.Error, OSError):
        return {"messages": [], "has_more": False, "unavailable": True}
    has_more = len(rows) > limit
    rows = list(reversed(rows[:limit]))
    return {
        "messages": [
            {
                "id": r["id"],
                "role": r["role"],
                "content": r["content"] or "",
                "tool_name": r["tool_name"],
                "tool_calls": _parse_tool_calls(r["tool_calls"]),
                "reasoning": r["reasoning_content"] or r["reasoning"] or "",
                "timestamp": _ts(r["timestamp"]),
                "platform_message_id": r["platform_message_id"],
                "finish_reason": r["finish_reason"],
            }
            for r in rows
        ],
        "has_more": has_more,
        "unavailable": False,
    }
