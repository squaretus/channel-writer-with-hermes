"""Читатель расписания Hermes для экрана «Расписание»: прямое read-only чтение cron-конфига
(`<cron_dir>/jobs.json` на общем томе) + история прогонов из state.db (cron-сессии).

Только просмотр — мутациями (create/update/delete) владеет НАТИВНЫЙ cronjob-тул Hermes, который
агент дёргает из чата. jobs.json — единственный источник; схема внутренняя для Hermes 0.18, любая
ошибка чтения деградирует в `unavailable` (заглушка на фронте), не в 500. Функции синхронные —
роуты зовут через asyncio.to_thread.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any

from .hermes_chat import _connect  # общий read-only sqlite-коннект (file:…?mode=ro + query_only)


def _ts(value: Any) -> datetime | None:
    """Время из cron: ISO-строка (created_at/next_run_at) ИЛИ unix-float. → aware UTC."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _friendly_ru(schedule: dict) -> str:
    """PURE: человекочитаемое расписание. interval → «каждые N ч/мин / раз в сутки»,
    cron → выражение, once → дата. Фолбэк — исходный display."""
    kind = schedule.get("kind")
    if kind == "interval":
        m = schedule.get("minutes")
        if isinstance(m, int) and m > 0:
            if m % 1440 == 0:
                d = m // 1440
                return "раз в сутки" if d == 1 else f"раз в {d} сут"
            if m % 60 == 0:
                return f"каждые {m // 60} ч"
            return f"каждые {m} мин"
    elif kind == "cron":
        expr = schedule.get("expr")
        if expr:
            return f"cron: {expr}"
    elif kind == "once":
        at = _ts(schedule.get("run_at"))
        if at:
            return f"однократно {at.astimezone(timezone.utc).strftime('%d.%m %H:%M UTC')}"
    return schedule.get("display") or "—"


def _jobs_path(cron_dir: str) -> str:
    return os.path.join(cron_dir, "jobs.json")


def list_jobs(cron_dir: str) -> dict[str, Any]:
    """Задачи расписания для экрана «Расписание». Файла нет / битый JSON → unavailable
    (gateway перезаписывает jobs.json атомарно — при гонке даём 1 ретрай)."""
    if not cron_dir:
        return {"jobs": [], "unavailable": True}
    path = _jobs_path(cron_dir)
    data = None
    for attempt in range(2):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            break
        except FileNotFoundError:
            return {"jobs": [], "unavailable": True}
        except (json.JSONDecodeError, OSError):
            if attempt == 0:
                continue  # редкий момент между temp+rename gateway — перечитать
            return {"jobs": [], "unavailable": True}
    raw = data.get("jobs", []) if isinstance(data, dict) else []
    return {
        "jobs": [
            {
                "id": j.get("id"),
                "name": j.get("name") or j.get("id"),
                "prompt": j.get("prompt") or "",
                "schedule": {
                    "kind": (j.get("schedule") or {}).get("kind"),
                    "minutes": (j.get("schedule") or {}).get("minutes"),
                    "expr": (j.get("schedule") or {}).get("expr"),
                    "display": (j.get("schedule") or {}).get("display")
                    or j.get("schedule_display"),
                },
                "friendly": _friendly_ru(j.get("schedule") or {}),
                "enabled": bool(j.get("enabled", True)),
                "state": j.get("state"),
                "paused_at": _ts(j.get("paused_at")),
                "deliver": j.get("deliver"),
                "next_run_at": _ts(j.get("next_run_at")),
                "last_run_at": _ts(j.get("last_run_at")),
                "last_status": j.get("last_status"),
                "last_error": j.get("last_error") or "",
                "last_delivery_error": j.get("last_delivery_error") or "",
                "created_at": _ts(j.get("created_at")),
            }
            for j in raw
            if isinstance(j, dict)
        ],
        "unavailable": False,
    }


def job_exists(cron_dir: str, name: str) -> bool:
    """Есть ли задача с таким именем (для 404 на /runs)."""
    return any(j["name"] == name for j in list_jobs(cron_dir)["jobs"])


def job_runs(state_db: str, name: str, limit: int = 20) -> list[dict[str, Any]]:
    """История прогонов задачи: cron-сессии из state.db, чей title начинается с имени задачи
    (Hermes пишет `<name> · <дата>`). Для линка в «Админ-чат» (/chat/{session_id})."""
    if not state_db:
        return []
    try:
        with _connect(state_db) as con:
            rows = con.execute(
                "SELECT id, title, started_at FROM sessions "
                "WHERE source = 'cron' AND title LIKE ? ORDER BY started_at DESC LIMIT ?",
                (f"{name} %", limit),
            ).fetchall()
    except (sqlite3.Error, OSError):
        return []
    return [
        {"session_id": r["id"], "title": r["title"], "started_at": _ts(r["started_at"])}
        for r in rows
    ]
