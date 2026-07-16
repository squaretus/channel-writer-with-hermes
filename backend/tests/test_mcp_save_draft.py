"""save_draft честно сообщает про картинку (has_media/media_path в ответе).

Причина теста (баг 08.07.2026): save_draft авто-подставляет картинку из новости (_resolve_media_path),
но раньше возвращал только draft_id → модель не знала, приложилась ли картинка, и в отчёте владельцу
врала «картинки нет», хотя в черновике она была. Границы БД (resolve/SessionLocal/create_post) — фейки.
"""
import uuid

import pytest


class _FakeSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class _FakePost:
    def __init__(self):
        self.id = uuid.uuid4()
        self.summary = None


def _patch_db(monkeypatch, resolved_media_path, notified=True):
    """Замокать границы save_draft: резолв картинки, сессию, запись поста, фильтр источников
    и авто-превью владельцу (боты/БД в юнитах не трогаем)."""
    from app.mcp import registry
    from app.mcp.tools import save_draft as sd

    async def fake_resolve(_mid, _media_path):
        return resolved_media_path

    async def fake_create_post(*_a, **_k):
        return _FakePost()

    async def fake_record(_name):
        return None

    async def fake_existing(_s, mids):
        return mids

    async def fake_urls(_s, _mids):
        return []

    async def fake_notify(*_a, **_k):
        return "901" if notified else None

    async def fake_dup(*_a, **_k):
        return None

    async def fake_title(*_a, **_k):
        return ""

    async def fake_dedup(*_a, **_k):
        return sd.event_dedup.DedupVerdict(False, "no_match")

    monkeypatch.setattr(sd, "_resolve_media_path", fake_resolve)
    monkeypatch.setattr(sd, "SessionLocal", lambda: _FakeSession())
    monkeypatch.setattr(sd, "_first_source_title", fake_title)
    monkeypatch.setattr(sd.event_dedup, "check_event", fake_dedup)
    monkeypatch.setattr(sd.posts_svc, "find_recent_duplicate_draft", fake_dup)
    monkeypatch.setattr(sd.posts_svc, "create_post", fake_create_post)
    monkeypatch.setattr(sd, "_existing_message_ids", fake_existing)
    monkeypatch.setattr(sd, "_source_urls", fake_urls)
    monkeypatch.setattr(sd, "_notify_owner_draft", fake_notify)
    monkeypatch.setattr(registry, "_record_usage", fake_record)


@pytest.mark.asyncio
async def test_save_draft_reports_has_media_true_when_image_attached(monkeypatch):
    """Картинка приложилась (в т.ч. авто-подстановкой по source_message_id) → has_media=True + media_path"""
    from app.mcp.tools import save_draft as sd

    _patch_db(monkeypatch, "/media/pic/x.jpg")
    res = await sd.save_draft("Пост", source_message_id=str(uuid.uuid4()))
    assert res["ok"] is True
    assert res["has_media"] is True
    assert res["media_path"] == "/media/pic/x.jpg"


@pytest.mark.asyncio
async def test_save_draft_reports_has_media_false_when_no_image(monkeypatch):
    """Картинки нет → has_media=False, media_path=None (модель не должна писать «с картинкой»)"""
    from app.mcp.tools import save_draft as sd

    _patch_db(monkeypatch, None)
    res = await sd.save_draft("Пост без картинки")
    assert res["ok"] is True
    assert res["has_media"] is False
    assert res["media_path"] is None


@pytest.mark.asyncio
async def test_save_draft_merges_single_and_list_source_ids(monkeypatch):
    """source_message_id + source_message_ids мерджатся: одиночный ПЕРВЫМ, дубли отброшены →
    create_post получает message_ids=[a, b] (has_many источников)"""
    from app.mcp.tools import save_draft as sd

    a, b = uuid.uuid4(), uuid.uuid4()
    captured: dict = {}

    async def fake_create_post(*_a, **kw):
        captured.update(kw)
        return _FakePost()

    _patch_db(monkeypatch, None)
    monkeypatch.setattr(sd.posts_svc, "create_post", fake_create_post)

    res = await sd.save_draft("Пост", source_message_id=str(a), source_message_ids=[str(a), str(b)])
    assert res["ok"] is True
    assert captured["message_ids"] == [a, b]


@pytest.mark.asyncio
async def test_save_draft_stores_clean_channel_text(monkeypatch):
    """Черновик = ровно то, что уйдёт в канал: CTA-хвост и строка «Источник» вырезаются
    (источники живут в post_sources, владельцу их шлёт служебное сообщение)"""
    from app.mcp.tools import save_draft as sd

    captured: dict = {}

    async def fake_create_post(*_a, **kw):
        captured.update(kw)
        return _FakePost()

    _patch_db(monkeypatch, None)
    monkeypatch.setattr(sd.posts_svc, "create_post", fake_create_post)

    raw = "Заголовок\n\nТело поста.\n\nИсточник: https://example.com/a\n\nжду апрува публикации или правки"
    res = await sd.save_draft(raw)
    assert res["ok"] is True
    assert captured["text"] == "Заголовок\n\nТело поста."


@pytest.mark.asyncio
async def test_save_draft_reports_owner_notified(monkeypatch):
    """owner_notified прокидывается из авто-превью: false → модель должна показать пост сама"""
    from app.mcp.tools import save_draft as sd

    _patch_db(monkeypatch, None, notified=False)
    res = await sd.save_draft("Пост")
    assert res["owner_notified"] is False


@pytest.mark.asyncio
async def test_save_draft_success_requires_current_run_to_stop(monkeypatch):
    """Успешное сохранение завершает автономный проход: слабая модель не идёт в edit/get/publish."""
    from app.mcp.tools import save_draft as sd

    _patch_db(monkeypatch, None)
    res = await sd.save_draft("Русский текст черновика")

    assert res["ok"] is True
    assert res["next_action"] == "stop"
    assert res["draft_finalized_for_this_run"] is True


@pytest.mark.asyncio
async def test_save_draft_rejects_english_before_database(monkeypatch):
    """Полностью английская генерация → отказ до резолва картинки и БД, а не плохой черновик."""
    from app.mcp.tools import save_draft as sd

    async def boom_resolve(*_a, **_k):
        raise AssertionError("границы БД/медиа не должны вызываться для нерусского текста")

    monkeypatch.setattr(sd, "_resolve_media_path", boom_resolve)
    res = await sd.save_draft(
        "Jamie Dimon warns: AI makes cyber threats far worse\n\n"
        "Businesses should strengthen cyber defenses now."
    )

    assert res["ok"] is False
    assert res["validation_errors"][0]["code"] == "non_russian_text"
    assert res["next_action"] == "rewrite_in_russian_then_save_once"


@pytest.mark.asyncio
async def test_save_draft_returns_cjk_style_warning(monkeypatch):
    """CJK-символ внутри русского слова → style_warnings (объективный Unicode-артефакт, не вкусовщина)"""
    from app.mcp.tools import save_draft as sd

    _patch_db(monkeypatch, None)

    res = await sd.save_draft(text="лучшая推荐ка", topics=["anthropic"])
    assert res["ok"] is True
    assert res["style_warnings"] == [
        {
            "code": "cjk_characters",
            "message": "В тексте есть CJK-символы: 推荐",
        }
    ]


@pytest.mark.asyncio
async def test_save_draft_rejects_over_limit_text(monkeypatch):
    """Текст длиннее лимита Telegram → ok=False с понятной ошибкой, БД не трогаем (create_post не зван) —
    отказ на MCP-границе, а не молчаливая обрезка у бота"""
    from app.services import post_actions

    from app.mcp.tools import save_draft as sd

    async def boom_create(*_a, **_k):
        raise AssertionError("create_post не должен вызываться при сверхлимитном тексте")

    _patch_db(monkeypatch, None)
    monkeypatch.setattr(sd.posts_svc, "create_post", boom_create)

    res = await sd.save_draft("x" * (post_actions.TG_TEXT_LIMIT + 1))
    assert res["ok"] is False
    assert "лимит" in res["error"]


@pytest.mark.asyncio
async def test_save_draft_warns_when_topics_empty(monkeypatch):
    """Пустые topics → memory_warning (recent_posts/find_posts хуже ловят дубли без тегов)"""
    from app.mcp.tools import save_draft as sd

    _patch_db(monkeypatch, None)
    res = await sd.save_draft(text="Нормальный текст", topics=[])
    assert res["ok"] is True
    assert res["memory_warning"] == "topics пустые — recent_posts/find_posts хуже ловят дубли"
