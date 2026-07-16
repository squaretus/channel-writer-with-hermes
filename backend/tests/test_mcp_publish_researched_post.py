"""publish_researched_post: атомарная автопубликация. Валидный текст уходит РОВНО одним постом
с публичной строкой источников; невалидный/дубль/ошибка Telegram — ничего не публикуют (e2e — нужна БД)."""
import uuid

import pytest
from sqlalchemy import delete

from app.config import settings
from app.database import SessionLocal
from app.mcp import registry
from app.mcp.tools.publish_researched_post import publish_researched_post
from app.models.post import Post
from app.models.research_read import ResearchRead
from app.services import autopublish, event_dedup
from app.services import posts as posts_svc
from app.telegram.bot import SentPost

GOOD_TEXT = (
    "**Нейроинтерфейс научился печатать мыслью быстрее прежнего**\n\n"
    "Исследователи показали имплант, который переводит попытку речи в текст со средней скоростью около "
    "шестидесяти слов в минуту — это примерно вдвое быстрее прошлогодних систем и заметно ближе к темпу "
    "обычного разговора. Участник эксперимента, потерявший речь несколько лет назад, за первый час набрал "
    "связный абзац без заранее заготовленных фраз.\n\n"
    "Ключевое отличие — новый декодер, который опирается не на отдельные буквы, а на фонемы, и достраивает "
    "слово по контексту. За счёт этого система реже застревает на редких терминах и меньше ошибается на "
    "именах собственных, где прежние модели теряли до трети точности.\n\n"
    "Инженеры отдельно подчёркивают энергопрофиль: чип потребляет на порядок меньше прежнего и не требует "
    "внешнего охлаждения, поэтому его можно носить целый день. Это снимает главный практический барьер, "
    "из-за которого ранние прототипы оставались лабораторными.\n\n"
    "Осталось пройти клинические испытания на большей выборке и доказать, что точность держится месяцами, "
    "а не первые недели после калибровки. До этого о серийном медицинском применении говорить рано."
)


async def _reset_channel():
    async with SessionLocal() as s:
        await s.execute(delete(Post).where(Post.target == "@ch"))
        await s.commit()


async def _make_two_refs():
    """Два источника с РАЗНЫМИ доменами. URL уникальны на вызов: это разные статьи, и event-дедуп
    (слой same_url) иначе честно опознал бы пост соседнего теста как ту же статью."""
    slug = uuid.uuid4().hex
    async with SessionLocal() as s:
        a = ResearchRead(id=uuid.uuid4(), url=f"https://anthropic.com/news/{slug}", domain="anthropic.com", title="Anthropic")
        b = ResearchRead(id=uuid.uuid4(), url=f"https://wired.com/story/{slug}", domain="wired.com", title="WIRED")
        s.add_all([a, b])
        await s.commit()
        return [str(a.id), str(b.id)]


def _setup(monkeypatch):
    async def _noop(_name):
        return None

    monkeypatch.setattr(registry, "_record_usage", _noop)
    monkeypatch.setattr(settings, "tg_bot_token", "t")
    monkeypatch.setattr(settings, "tg_target_channel", "@ch")
    monkeypatch.setattr(settings, "tg_autopublish_enabled", True)


@pytest.mark.asyncio
async def test_publish_researched_post_sends_exact_validated_text_once(monkeypatch):
    _setup(monkeypatch)
    await _reset_channel()
    sent = []

    async def fake_send(text, media):
        sent.append((text, media))
        return SentPost(main_id="65", photo_id=None)

    monkeypatch.setattr(autopublish, "_send_to_channel", fake_send)
    refs = await _make_two_refs()
    result = await publish_researched_post(
        text=GOOD_TEXT,
        source_message_ids=[str(uuid.uuid4())],
        research_refs=refs,
        media_path="/media/web_abc/0.jpg",
        summary="Краткая память",
        topics=["tgchan-e2e-neuro"],
    )
    assert result["ok"] is True
    assert len(sent) == 1
    assert "Источники:" in sent[0][0]


@pytest.mark.asyncio
async def test_publish_invalid_text_sends_nothing(monkeypatch):
    _setup(monkeypatch)
    sent = []

    async def fake_send(text, media):
        sent.append(text)
        return SentPost(main_id="1", photo_id=None)

    monkeypatch.setattr(autopublish, "_send_to_channel", fake_send)
    result = await publish_researched_post(
        text="**Коротко**\n\nОдна фраза.",
        source_message_ids=[],
        research_refs=await _make_two_refs(),
        summary="s",
        topics=["tgchan-e2e-short"],
    )
    assert result["ok"] is False
    assert sent == []
    assert result["next_action"] in ("rewrite_once", "stop_without_post")


@pytest.mark.asyncio
async def test_publish_same_event_sends_nothing(monkeypatch):
    """Тот же инфоповод — не выпускаем. Блокирует вердикт event-дедупа, а не пересечение тегов."""
    _setup(monkeypatch)
    sent = []

    async def fake_send(text, media):
        sent.append(text)
        return SentPost(main_id="2", photo_id=None)

    async def fake_check(session, **kwargs):
        return event_dedup.DedupVerdict(True, "same_event", matched_post_id="p1", similarity=0.94)

    monkeypatch.setattr(autopublish, "_send_to_channel", fake_send)
    monkeypatch.setattr(event_dedup, "check_event", fake_check)
    result = await publish_researched_post(
        text=GOOD_TEXT,
        source_message_ids=[],
        research_refs=await _make_two_refs(),
        summary="s",
        topics=["tgchan-e2e-dup"],
    )
    assert result["ok"] is False
    assert sent == []
    assert result["outcome"] == "duplicate_event"
    assert result["next_action"] == "stop_without_post"


@pytest.mark.asyncio
async def test_shared_topics_alone_do_not_block_a_different_event(monkeypatch):
    """РЕГРЕСС 16.07.2026: Grok Build отклонялся как дубль поста про Claude Code — общий тег `ai`.
    Разные события с общими тегами публикуются; иначе агента выдавливает на off-topic."""
    _setup(monkeypatch)
    await _reset_channel()
    sent = []

    async def fake_send(text, media):
        sent.append(text)
        return SentPost(main_id="71", photo_id=None)

    monkeypatch.setattr(autopublish, "_send_to_channel", fake_send)
    async with SessionLocal() as s:
        await posts_svc.create_post(
            s, text="прошлый пост", target="@ch", status="posted",
            summary="Anthropic выпустил Claude Code", topics=["ai", "anthropic", "open-source"],
        )
    result = await publish_researched_post(
        text=GOOD_TEXT,
        source_message_ids=[],
        research_refs=await _make_two_refs(),
        summary="xAI открыла исходники Grok Build и сняла лимиты",
        topics=["ai", "xai", "open-source"],
    )
    assert result["ok"] is True
    assert len(sent) == 1


@pytest.mark.asyncio
async def test_shadow_mode_validates_but_does_not_send(monkeypatch):
    sent: list = []

    async def _noop(_n):
        return None

    async def fake_send(text, media):
        sent.append(text)
        return SentPost(main_id="9", photo_id=None)

    monkeypatch.setattr(registry, "_record_usage", _noop)
    monkeypatch.setattr(settings, "tg_bot_token", "t")
    monkeypatch.setattr(settings, "tg_target_channel", "@ch")
    monkeypatch.setattr(settings, "tg_autopublish_enabled", False)
    monkeypatch.setattr(autopublish, "_send_to_channel", fake_send)
    result = await publish_researched_post(
        text=GOOD_TEXT,
        source_message_ids=[],
        research_refs=await _make_two_refs(),
        summary="s",
        topics=["tgchan-e2e-shadow"],
    )
    assert result["ok"] is True
    assert result["shadow"] is True
    assert result["outcome"] == "shadow_would_publish"
    assert sent == []


@pytest.mark.asyncio
async def test_publish_telegram_error_does_not_mark_posted(monkeypatch):
    _setup(monkeypatch)
    await _reset_channel()

    async def boom_send(text, media):
        raise RuntimeError("telegram down")

    monkeypatch.setattr(autopublish, "_send_to_channel", boom_send)
    result = await publish_researched_post(
        text=GOOD_TEXT,
        source_message_ids=[],
        research_refs=await _make_two_refs(),
        summary="s",
        topics=["tgchan-e2e-boom"],
    )
    assert result["ok"] is False
    async with SessionLocal() as s:
        from sqlalchemy import select

        rows = (await s.execute(select(Post).where(Post.target == "@ch"))).scalars().all()
    assert rows and all(p.status != "posted" for p in rows)
