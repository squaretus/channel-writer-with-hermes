"""Идемпотентность save_draft: повторный вызов в одном прогоне не плодит дубли черновиков.

Причина (баг 11.07.2026): слабая модель в одной cron-сессии звала save_draft дважды подряд
(~10-40с) → две почти одинаковые записи в posts + два превью владельцу («как будто два процесса
Гермеса»). Диагностика по state.db показала: сессия ОДНА, вызовов save_draft два. Фикс —
find_recent_duplicate_draft: дубль по набору источников (set-equal) ИЛИ нормализованному тексту
→ отдаём существующий draft_id, ничего не создаём и не шлём владельцу повторно.
Границы БД — фейки (сеть/Postgres в юнитах не трогаем).
"""
import types
import uuid

from app.services import posts as posts_svc


class _Fake:
    """Фейк границы БД: execute здесь не зовём (recent_drafts/post_source_ids подменяются)."""


# --- сервис find_recent_duplicate_draft ---


async def test_duplicate_by_same_source_ids(monkeypatch):
    """Тот же набор источников (несмотря на другой текст) → возвращает существующий черновик"""
    a, b = uuid.uuid4(), uuid.uuid4()
    existing = types.SimpleNamespace(id=uuid.uuid4(), text="совсем другой текст")

    async def fake_recent(_s, *, minutes=30, limit=25):
        return [existing]

    async def fake_map(_s, _pids):
        return {existing.id: {a, b}}

    monkeypatch.setattr(posts_svc, "recent_drafts", fake_recent)
    monkeypatch.setattr(posts_svc, "post_sources_map", fake_map)

    dup = await posts_svc.find_recent_duplicate_draft(_Fake(), text="новый вариант", message_ids=[b, a])
    assert dup is existing  # порядок источников не важен — сравнение по множеству


async def test_duplicate_by_same_normalized_text(monkeypatch):
    """Тот же текст с точностью до пробелов/переводов строк → дубль (даже без источников)"""
    existing = types.SimpleNamespace(id=uuid.uuid4(), text="Заголовок\n\nТело поста.")

    async def fake_recent(_s, *, minutes=30, limit=25):
        return [existing]

    monkeypatch.setattr(posts_svc, "recent_drafts", fake_recent)

    dup = await posts_svc.find_recent_duplicate_draft(
        _Fake(), text="Заголовок\n\n  Тело поста.", message_ids=None
    )
    assert dup is existing


async def test_no_duplicate_when_text_and_sources_differ(monkeypatch):
    """Другой текст и другие источники → None (не блокируем нормальный новый черновик)"""
    existing = types.SimpleNamespace(id=uuid.uuid4(), text="Первая новость")

    async def fake_recent(_s, *, minutes=30, limit=25):
        return [existing]

    async def fake_map(_s, _pids):
        return {existing.id: {uuid.uuid4()}}

    monkeypatch.setattr(posts_svc, "recent_drafts", fake_recent)
    monkeypatch.setattr(posts_svc, "post_sources_map", fake_map)

    dup = await posts_svc.find_recent_duplicate_draft(
        _Fake(), text="Вторая новость", message_ids=[uuid.uuid4()]
    )
    assert dup is None


async def test_no_duplicate_when_window_empty(monkeypatch):
    """Свежих черновиков в окне нет → None"""

    async def fake_recent(_s, *, minutes=30, limit=25):
        return []

    monkeypatch.setattr(posts_svc, "recent_drafts", fake_recent)
    assert await posts_svc.find_recent_duplicate_draft(_Fake(), text="что угодно", message_ids=None) is None


# --- save_draft отдаёт дубль без create/notify ---


class _Ctx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


async def test_save_draft_returns_existing_draft_without_create_or_notify(monkeypatch):
    """Дубль найден → ответ duplicate=True со старым draft_id; create_post и превью НЕ вызываются"""
    from app.mcp import registry
    from app.mcp.tools import save_draft as sd

    dup_post = types.SimpleNamespace(id=uuid.uuid4(), media=[{"path": "/media/x.jpg"}])
    calls = {"create": 0, "notify": 0}

    async def fake_dup(_s, *, text, message_ids, minutes=30):
        return dup_post

    async def fake_create(*_a, **_k):
        calls["create"] += 1
        return types.SimpleNamespace(id=uuid.uuid4(), summary=None)

    async def fake_notify(*_a, **_k):
        calls["notify"] += 1
        return True

    async def fake_resolve(_m, _p):
        return None

    async def fake_existing(_s, mids):
        return mids

    async def fake_urls(_s, _m):
        return []

    async def fake_record(_n):
        return None

    monkeypatch.setattr(sd, "SessionLocal", lambda: _Ctx())
    monkeypatch.setattr(sd, "_resolve_media_path", fake_resolve)
    monkeypatch.setattr(sd, "_existing_message_ids", fake_existing)
    monkeypatch.setattr(sd, "_source_urls", fake_urls)
    monkeypatch.setattr(sd, "_notify_owner_draft", fake_notify)
    monkeypatch.setattr(sd.posts_svc, "find_recent_duplicate_draft", fake_dup)
    monkeypatch.setattr(sd.posts_svc, "create_post", fake_create)
    monkeypatch.setattr(registry, "_record_usage", fake_record)

    res = await sd.save_draft("Пост", source_message_id=str(uuid.uuid4()))
    assert res["ok"] is True
    assert res["duplicate"] is True
    assert res["draft_id"] == str(dup_post.id)
    assert res["has_media"] is True  # draft_media_path прочитал media дубля
    assert res["owner_notified"] is False
    assert calls == {"create": 0, "notify": 0}
