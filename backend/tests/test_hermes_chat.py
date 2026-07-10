"""«Админ-чат»: прямое read-only чтение SQLite state.db Hermes (сессии + сообщения-баблы).
Граница — временный SQLite-файл с мини-схемой Hermes 0.18; наша БД не участвует."""
import json
import sqlite3

import pytest

from app.services.hermes_chat import get_messages, list_sessions

_TS = 1783600000.0  # unix-время в схеме Hermes — REAL


@pytest.fixture()
def state_db(tmp_path):
    """Мини-state.db: TG-диалог владельца (user/assistant/tool/session_meta) + cron-сессия."""
    path = str(tmp_path / "state.db")
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE sessions (
            id TEXT PRIMARY KEY, source TEXT NOT NULL, user_id TEXT, chat_id TEXT,
            chat_type TEXT, display_name TEXT, title TEXT, model TEXT,
            started_at REAL NOT NULL, ended_at REAL, message_count INTEGER DEFAULT 0
        );
        CREATE TABLE messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, role TEXT NOT NULL,
            content TEXT, tool_calls TEXT, tool_name TEXT, timestamp REAL NOT NULL,
            finish_reason TEXT, reasoning TEXT, reasoning_content TEXT, platform_message_id TEXT
        );
        """
    )
    con.execute(
        "INSERT INTO sessions VALUES ('tg1','telegram','1439940104','1439940104','dm',"
        "'Павел',NULL,'custom/router',?,NULL,4)",
        (_TS,),
    )
    con.execute(
        "INSERT INTO sessions VALUES ('cron1','cron',NULL,NULL,NULL,NULL,NULL,"
        "'custom/router',?,?,2)",
        (_TS + 100, _TS + 200),
    )
    tool_calls = json.dumps([
        {"id": "c1", "type": "function",
         "function": {"name": "tool_call", "arguments": '{"name":"get_pending"}'}},
    ])
    rows = [
        ("tg1", "session_meta", "служебное — не показываем", None, None, _TS + 1),
        ("tg1", "user", "публикуй", None, None, _TS + 2),
        ("tg1", "assistant", "Есть черновик! Публикую.", tool_calls, None, _TS + 3),
        ("tg1", "tool", '{"ok": true}', None, "mcp__tgchan__approve_draft", _TS + 4),
        ("tg1", "assistant", "Готово! Пост опубликован.", None, None, _TS + 5),
        ("cron1", "user", "[cron] промпт пайплайна", None, None, _TS + 101),
        ("cron1", "assistant", "Новостей нет.", None, None, _TS + 102),
    ]
    for sid, role, content, tc, tool_name, ts in rows:
        con.execute(
            "INSERT INTO messages (session_id, role, content, tool_calls, tool_name, timestamp,"
            " reasoning_content) VALUES (?,?,?,?,?,?,?)",
            (sid, role, content, tc, tool_name, ts, "думаю…" if role == "assistant" else None),
        )
    con.commit()
    con.close()
    return path


def test_list_sessions_fresh_first(state_db):
    """Сессии свежие сверху; поля для левой панели (источник, имя, счётчик) на месте"""
    res = list_sessions(state_db)
    assert res["unavailable"] is False
    assert [s["id"] for s in res["sessions"]] == ["cron1", "tg1"]
    tg = res["sessions"][1]
    assert tg["source"] == "telegram" and tg["display_name"] == "Павел"
    assert tg["chat_type"] == "dm" and tg["message_count"] == 4
    assert tg["started_at"].tzinfo is not None  # aware UTC


def test_get_messages_chronological_without_meta(state_db):
    """Сообщения в хронологии; session_meta отфильтрован; tool_calls распарсены компактно"""
    res = get_messages(state_db, "tg1")
    roles = [m["role"] for m in res["messages"]]
    assert roles == ["user", "assistant", "tool", "assistant"]
    assert res["has_more"] is False
    call = res["messages"][1]["tool_calls"][0]
    assert call["name"] == "tool_call" and "get_pending" in call["arguments"]
    assert res["messages"][1]["reasoning"] == "думаю…"
    assert res["messages"][2]["tool_name"] == "mcp__tgchan__approve_draft"


def test_get_messages_before_id_pagination(state_db):
    """Курсор «Показать раньше»: limit+before_id листают хвост назад, has_more честный"""
    tail = get_messages(state_db, "tg1", limit=2)
    assert [m["role"] for m in tail["messages"]] == ["tool", "assistant"]
    assert tail["has_more"] is True
    older = get_messages(state_db, "tg1", before_id=tail["messages"][0]["id"], limit=2)
    assert [m["role"] for m in older["messages"]] == ["user", "assistant"]
    assert older["has_more"] is False


def test_get_messages_unknown_session(state_db):
    """Неизвестная сессия → None (роут превращает в 404)"""
    assert get_messages(state_db, "нет-такой") is None


def test_unavailable_on_missing_file(tmp_path):
    """Файла нет / путь пуст → мягкий unavailable (заглушка на фронте), не исключение"""
    res = list_sessions(str(tmp_path / "нет.db"))
    assert res == {"sessions": [], "unavailable": True}
    assert list_sessions("")["unavailable"] is True
    msgs = get_messages(str(tmp_path / "нет.db"), "x")
    assert msgs["unavailable"] is True and msgs["messages"] == []


async def test_chat_routes_wire_service(monkeypatch, state_db):
    """Роуты дергают читателя с путём из settings; неизвестная сессия → HTTP 404"""
    import pytest as _pytest
    from fastapi import HTTPException

    from app.api.v1 import admin_chat

    monkeypatch.setattr(admin_chat.settings, "hermes_state_db", state_db)
    sessions = await admin_chat.chat_sessions()
    assert [s["id"] for s in sessions["sessions"]] == ["cron1", "tg1"]

    msgs = await admin_chat.chat_messages("tg1", before_id=None, limit=300)
    assert len(msgs["messages"]) == 4

    with _pytest.raises(HTTPException) as e:
        await admin_chat.chat_messages("нет-такой", before_id=None, limit=300)
    assert e.value.status_code == 404
