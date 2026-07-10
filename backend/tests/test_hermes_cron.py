"""Экран «Расписание»: read-only чтение cron-конфига Hermes (jobs.json) + история прогонов
(cron-сессии из state.db). Граница — временные файлы; наша БД не участвует."""
import json
import sqlite3

import pytest

from app.services.hermes_cron import _friendly_ru, job_exists, job_runs, list_jobs

_TS = 1783600000.0


def _write_jobs(cron_dir, jobs):
    (cron_dir / "jobs.json").write_text(
        json.dumps({"jobs": jobs, "updated_at": "2026-07-09T12:00:00+00:00"}, ensure_ascii=False),
        encoding="utf-8",
    )
    return str(cron_dir)


def test_friendly_ru_schedule_kinds():
    """Человекочитаемое расписание: интервал → часы/сутки/минуты, cron → выражение, once → дата"""
    assert _friendly_ru({"kind": "interval", "minutes": 180}) == "каждые 3 ч"
    assert _friendly_ru({"kind": "interval", "minutes": 1440}) == "раз в сутки"
    assert _friendly_ru({"kind": "interval", "minutes": 2880}) == "раз в 2 сут"
    assert _friendly_ru({"kind": "interval", "minutes": 30}) == "каждые 30 мин"
    assert _friendly_ru({"kind": "cron", "expr": "0 9 * * *"}) == "cron: 0 9 * * *"
    assert _friendly_ru({"kind": "once", "run_at": "2026-07-10T09:00:00+00:00"}).startswith("однократно")
    assert _friendly_ru({"display": "every 3h"}) == "every 3h"  # фолбэк


def test_list_jobs_normalizes_fields(tmp_path):
    """Задачи нормализуются: расписание+friendly, статусы, ISO/unix время → aware datetime"""
    cron = _write_jobs(tmp_path, [
        {
            "id": "abc123", "name": "tgchan-pipeline", "prompt": "Ты — редактор…",
            "schedule": {"kind": "interval", "minutes": 180, "display": "every 180m"},
            "enabled": True, "state": "scheduled", "deliver": "telegram",
            "next_run_at": "2026-07-09T15:34:40+00:00", "last_run_at": None,
            "last_status": None, "last_error": None, "created_at": "2026-07-09T12:34:40+00:00",
        },
    ])
    res = list_jobs(cron)
    assert res["unavailable"] is False
    j = res["jobs"][0]
    assert j["name"] == "tgchan-pipeline" and j["friendly"] == "каждые 3 ч"
    assert j["enabled"] is True and j["deliver"] == "telegram"
    assert j["next_run_at"].tzinfo is not None
    assert j["last_status"] is None and j["last_error"] == ""


def test_list_jobs_unavailable_on_missing_or_broken(tmp_path):
    """Нет файла / битый JSON / пустой путь → мягкий unavailable (заглушка), не исключение"""
    assert list_jobs(str(tmp_path))["unavailable"] is True  # jobs.json нет
    assert list_jobs("")["unavailable"] is True
    (tmp_path / "jobs.json").write_text("{битый", encoding="utf-8")
    assert list_jobs(str(tmp_path))["unavailable"] is True


def test_job_exists(tmp_path):
    """job_exists — по имени (для 404 на /runs)"""
    cron = _write_jobs(tmp_path, [{"id": "x", "name": "tgchan-retro", "schedule": {}}])
    assert job_exists(cron, "tgchan-retro") is True
    assert job_exists(cron, "нет-такой") is False


@pytest.fixture()
def state_db(tmp_path):
    """Мини-state.db: cron-сессии с title `<имя> · дата` + посторонняя telegram-сессия."""
    path = str(tmp_path / "state.db")
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT NOT NULL, title TEXT, started_at REAL NOT NULL)"
    )
    rows = [
        ("cron_h_1", "cron", "tgchan-pipeline · Jul 09 11:45", _TS + 300),
        ("cron_h_2", "cron", "tgchan-pipeline · Jul 09 08:45", _TS + 100),
        ("cron_h_3", "cron", "tgchan-retro · Jul 09 12:00", _TS + 200),
        ("tg1", "telegram", "Павел", _TS + 400),
    ]
    con.executemany("INSERT INTO sessions VALUES (?,?,?,?)", rows)
    con.commit()
    con.close()
    return path


def test_job_runs_filters_by_name_prefix(state_db):
    """История прогонов: только cron-сессии этой задачи (title-префикс), свежие сверху"""
    runs = job_runs(state_db, "tgchan-pipeline")
    assert [r["session_id"] for r in runs] == ["cron_h_1", "cron_h_2"]  # retro и telegram отсеяны
    assert runs[0]["started_at"].tzinfo is not None
    assert job_runs(state_db, "tgchan-retro")[0]["session_id"] == "cron_h_3"
    assert job_runs("", "tgchan-pipeline") == []  # нет пути → пусто


def test_job_runs_limit(state_db):
    """limit ограничивает историю"""
    assert len(job_runs(state_db, "tgchan-pipeline", limit=1)) == 1


async def test_cron_routes_wire_service(monkeypatch, tmp_path, state_db):
    """Роуты дергают читателя с путями из settings; неизвестная задача → HTTP 404"""
    from fastapi import HTTPException

    from app.api.v1 import admin_cron

    cron = _write_jobs(tmp_path, [
        {"id": "x", "name": "tgchan-pipeline", "prompt": "p",
         "schedule": {"kind": "interval", "minutes": 180}},
    ])
    monkeypatch.setattr(admin_cron.settings, "hermes_cron_dir", cron)
    monkeypatch.setattr(admin_cron.settings, "hermes_state_db", state_db)

    jobs = await admin_cron.cron_jobs()
    assert jobs["jobs"][0]["name"] == "tgchan-pipeline"

    runs = await admin_cron.cron_job_runs("tgchan-pipeline", limit=20)
    assert [r["session_id"] for r in runs["runs"]] == ["cron_h_1", "cron_h_2"]

    with pytest.raises(HTTPException) as e:
        await admin_cron.cron_job_runs("нет-такой", limit=20)
    assert e.value.status_code == 404
