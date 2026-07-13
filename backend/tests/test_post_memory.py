"""Память постов (дедуп + нарратив): summary/topics на постах, компактные тулы recent_posts/find_posts,
мягкий дедуп-нудж. Границы БД — фейковые сессии; тулы — с подменой сервиса.

Причина (баг 09.07.2026): агент репостнул «ChatGPT 5.6» через ~1.5ч — дедуп был только на уровне
messages.hash (одно событие из двух источников = два разных хеша). Теперь у постов есть саммари/теги,
и агент сверяется с recent_posts перед черновиком.
"""
import types
import uuid
from datetime import datetime, timezone

from app.mcp.helpers import _post_meta_dict
from app.services import posts as posts_svc
from app.services.posts import _summary_from_text, create_post


class _Fake:
    """Фейк границы БД: собирает add, commit/refresh — no-op."""

    def __init__(self):
        self.added = []

    def add(self, o):
        self.added.append(o)

    async def commit(self):
        pass

    async def refresh(self, o):
        pass


class _Ctx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _post(summary="Про X", topics=("openai",), external_id="5"):
    return types.SimpleNamespace(
        id=uuid.uuid4(), summary=summary, topics=list(topics), target="@ch",
        external_id=external_id, posted_at=datetime.now(timezone.utc),
    )


# --- create_post: summary/topics ---


async def test_create_post_stores_summary_and_normalizes_topics():
    """topics → lower-case + strip + дедуп (иначе матчинг recent/find промахивается); summary — как дан"""
    post = await create_post(
        _Fake(), text="Тело", target="@ch", summary="Кратко о сути",
        topics=["OpenAI", "openai", " Google ", ""],
    )
    assert post.summary == "Кратко о сути"
    assert post.topics == ["openai", "google"]


async def test_create_post_summary_fallback_from_text():
    """Агент не передал summary → берётся из текста (без LLM), не пусто"""
    post = await create_post(_Fake(), text="Первое предложение поста.", target="@ch")
    assert post.summary == "Первое предложение поста."
    assert post.topics == []


def test_summary_from_text_truncates_long_by_word():
    """Длинный текст → обрезка по границе слова с многоточием"""
    s = _summary_from_text("слово " * 100, cap=50)
    assert len(s) <= 51 and s.endswith("…") and " " in s


# --- _post_meta_dict: компактная карточка без полного текста ---


def test_post_meta_dict_compact_shape():
    """recent_posts/find_posts отдают саммари+теги+ссылку+возраст, БЕЗ полного текста поста"""
    d = _post_meta_dict(_post(summary="s", topics=("a", "b"), external_id="9"))
    assert d["post_url"] == "https://t.me/ch/9"
    assert d["summary"] == "s" and d["topics"] == ["a", "b"]
    assert d["age_hours"] is not None
    assert "text" not in d and "post_id" in d


# --- overlapping_recent_post: мягкий дедуп-нудж ---


async def test_overlapping_recent_post_flags_shared_topic(monkeypatch):
    """Пересечение тегов с недавним постом → возвращает тот пост (нудж «возможно дубль»)"""
    prev = _post(topics=("chatgpt", "openai"))

    async def fake_recent(_s, hours=24, limit=50):
        return [prev]

    monkeypatch.setattr(posts_svc, "recent_posted", fake_recent)
    assert await posts_svc.overlapping_recent_post(_Fake(), topics=["ChatGPT"]) is prev
    assert await posts_svc.overlapping_recent_post(_Fake(), topics=["nvidia"]) is None


async def test_overlapping_recent_post_empty_topics_short_circuits():
    """Пустые topics → None БЕЗ запроса в БД (фейк-сессия без execute это подтверждает)"""
    assert await posts_svc.overlapping_recent_post(_Fake(), topics=None) is None
    assert await posts_svc.overlapping_recent_post(_Fake(), topics=[]) is None


# --- MCP-тулы recent_posts / find_posts ---


async def test_recent_posts_tool_returns_compact(monkeypatch):
    """recent_posts → компактные карточки постов за окно"""
    from app.mcp import registry
    from app.mcp.tools import recent_posts as rp

    post = _post(summary="s", topics=("a",), external_id="5")

    async def fake_recent(_s, hours, limit):
        return [post]

    async def fake_record(_n):
        return None

    monkeypatch.setattr(rp, "SessionLocal", lambda: _Ctx())
    monkeypatch.setattr(rp.posts_svc, "recent_posted", fake_recent)
    monkeypatch.setattr(registry, "_record_usage", fake_record)

    out = await rp.recent_posts()
    assert out[0]["summary"] == "s" and out[0]["post_url"] == "https://t.me/ch/5"
    assert "text" not in out[0]


async def test_find_posts_tool_searches_and_empty_query_is_empty(monkeypatch):
    """find_posts по непустому query зовёт поиск; пустой query → [] (без запроса)"""
    from app.mcp import registry
    from app.mcp.tools import find_posts as fp

    called = {"q": None}

    async def fake_find(_s, *, query, statuses, limit):
        called["q"] = query
        return [_post()]

    async def fake_record(_n):
        return None

    monkeypatch.setattr(fp, "SessionLocal", lambda: _Ctx())
    monkeypatch.setattr(fp.news_search, "search_posts_live", fake_find)
    monkeypatch.setattr(registry, "_record_usage", fake_record)

    assert await fp.find_posts("   ") == [] and called["q"] is None  # пусто → без поиска
    out = await fp.find_posts("Илон Маск")
    assert called["q"] == "Илон Маск" and out[0]["post_url"] == "https://t.me/ch/5"


# --- save_draft прокидывает дедуп-нудж в ответ ---


async def test_save_draft_surfaces_overlap_warning(monkeypatch):
    """topics пересеклись с недавним постом → в ответе save_draft есть warning (не блок)"""
    import uuid as _uuid

    from app.mcp import registry
    from app.mcp.tools import save_draft as sd

    prev = _post(external_id="42")

    async def fake_overlap(_s, *, topics, hours=24):
        return prev

    async def fake_create(*_a, **_k):
        return types.SimpleNamespace(id=_uuid.uuid4(), summary="Про X")

    async def fake_resolve(_m, _p):
        return None

    async def fake_existing(_s, mids):
        return mids

    async def fake_urls(_s, _m):
        return []

    async def fake_notify(*_a, **_k):
        return True

    async def fake_record(_n):
        return None

    async def fake_dup(*_a, **_k):
        return None

    monkeypatch.setattr(sd, "SessionLocal", lambda: _Ctx())
    monkeypatch.setattr(sd, "_resolve_media_path", fake_resolve)
    monkeypatch.setattr(sd.posts_svc, "find_recent_duplicate_draft", fake_dup)
    monkeypatch.setattr(sd, "_existing_message_ids", fake_existing)
    monkeypatch.setattr(sd, "_source_urls", fake_urls)
    monkeypatch.setattr(sd, "_notify_owner_draft", fake_notify)
    monkeypatch.setattr(sd.posts_svc, "overlapping_recent_post", fake_overlap)
    monkeypatch.setattr(sd.posts_svc, "create_post", fake_create)
    monkeypatch.setattr(registry, "_record_usage", fake_record)

    res = await sd.save_draft("Пост про ту же тему", topics=["chatgpt"])
    assert res["ok"] is True
    assert "warning" in res and "42" in res["warning"]
