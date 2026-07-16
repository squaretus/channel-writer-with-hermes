"""Event-level дедуп: блокирует ТОЛЬКО тот же инфоповод.

Причина (прод, 16.07.2026): дедуп по пересечению тегов (`overlapping_recent_post`) считал дублем
любую вторую AI-новость за сутки — теги `ai`/`google`/`open-source` общие. За двое суток 18 отказов
`duplicate_topic` против 9 публикаций; агент перебирал OnePlus → Grok Build → Oversight Board и
публиковал Stranger Things, потому что у поп-культуры теги ни с чем не пересекались. Гейт отбирал
то, что дальше от темы канала. Тема поста кодом не решается — решает агент (e2e — нужна БД).
"""
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import delete

from app.database import SessionLocal
from app.models.message import Message
from app.models.post import Post
from app.services import event_dedup
from app.services.messages import save_message
from app.services.posts import create_post

TARGET = "@dedup-e2e"


async def _reset():
    async with SessionLocal() as s:
        await s.execute(delete(Post).where(Post.target == TARGET))
        await s.execute(delete(Message).where(Message.channel_key == "dedup-e2e"))
        await s.commit()


async def _message(session, title: str, url: str) -> uuid.UUID:
    return await save_message(session, None, {
        "channel_key": "dedup-e2e",
        "channel_title": "Dedup E2E",
        "title": title,
        "text": title,
        "url": url,
        "hash": uuid.uuid4().hex,
        "status": "pending",
        "received_at": datetime.now(timezone.utc),
    })


@pytest.mark.asyncio
async def test_source_already_turned_into_a_post_is_a_duplicate():
    """Новость, уже ставшая опубликованным постом, второй раз в канал не идёт."""
    await _reset()
    async with SessionLocal() as s:
        mid = await _message(s, "Anthropic запустил Claude for Teachers", "https://ex.com/1")
        post = await create_post(
            s, text="т", target=TARGET, status="posted", message_ids=[mid],
            summary="Claude for Teachers", topics=["anthropic"],
        )
        verdict = await event_dedup.check_event(
            s, source_message_ids=[mid], source_urls=[], title="Другой заголовок",
            summary="другое саммари", ranker=_no_vector_matches,
        )
    assert verdict.duplicate is True
    assert verdict.reason == "same_source"
    assert verdict.matched_post_id == str(post.id)


@pytest.mark.asyncio
async def test_same_article_via_another_aggregator_is_a_duplicate():
    """Тот же материал, пришедший с трекинг-хвостом и с www, — тот же инфоповод."""
    await _reset()
    async with SessionLocal() as s:
        post = await create_post(
            s, text="т", target=TARGET, status="posted", summary="s", topics=["ai"],
            research_sources=[{"url": "https://wired.com/story/ai-thing", "title": "WIRED", "kind": "primary"}],
        )
        verdict = await event_dedup.check_event(
            s, source_urls=["https://www.wired.com/story/ai-thing/?utm_source=tw"],
            title="Другая формулировка", summary="другое саммари", ranker=_no_vector_matches,
        )
    assert verdict.duplicate is True
    assert verdict.reason == "same_url"
    assert verdict.matched_post_id == str(post.id)


@pytest.mark.asyncio
async def test_different_article_on_the_same_domain_is_not_a_duplicate():
    """Дедуп по СТАТЬЕ, не по домену: у одного издания бывает две разные новости за день."""
    await _reset()
    async with SessionLocal() as s:
        await create_post(
            s, text="т", target=TARGET, status="posted", summary="s", topics=["ai"],
            research_sources=[{"url": "https://wired.com/story/first", "title": "WIRED", "kind": "primary"}],
        )
        verdict = await event_dedup.check_event(
            s, source_urls=["https://wired.com/story/second"],
            title="Вторая новость", summary="другое событие", ranker=_no_vector_matches,
        )
    assert verdict.duplicate is False
    assert verdict.reason == "no_match"


@pytest.mark.asyncio
async def test_same_event_retold_by_another_source_is_a_duplicate():
    """Тот же запуск, пересказанный другим источником и другими словами (в т.ч. на другом языке),
    — один инфоповод. Ловится только семантикой: ни id новости, ни URL уже не совпадают."""
    await _reset()
    async with SessionLocal() as s:
        post = await create_post(
            s, text="т", target=TARGET, status="posted",
            summary="Anthropic запустил Claude for Teachers", topics=["anthropic"],
        )

        async def ranker(_text, _limit):
            return [(post.id, 0.93)]

        verdict = await event_dedup.check_event(
            s, title="Anthropic launches Claude for Teachers",
            summary="Free tier for K-12 educators", ranker=ranker,
        )
    assert verdict.duplicate is True
    assert verdict.reason == "same_event"
    assert verdict.similarity == 0.93


@pytest.mark.asyncio
async def test_merely_related_event_stays_publishable():
    """Смежное, но другое событие (та же компания, другой инфоповод) — не дубль.
    Порог высокий: сомнение трактуем в пользу публикации, иначе канал молчит."""
    await _reset()
    async with SessionLocal() as s:
        post = await create_post(
            s, text="т", target=TARGET, status="posted",
            summary="Anthropic запустил Claude for Teachers", topics=["anthropic"],
        )

        async def ranker(_text, _limit):
            return [(post.id, 0.61)]

        verdict = await event_dedup.check_event(
            s, title="Anthropic привлёк раунд финансирования",
            summary="другое событие той же компании", ranker=ranker,
        )
    assert verdict.duplicate is False
    assert verdict.reason == "no_match"


@pytest.mark.asyncio
async def test_missing_semantic_layer_is_reported_not_silently_passed():
    """Нет embedding-провайдера / лежит Qdrant → fail-open, но ВСЛУХ: молчаливое «дублей нет»
    опаснее пропущенного дубля — публикация продолжается, недоступность видна в вердикте."""
    await _reset()

    async def unavailable(_text, _limit):
        return None

    async with SessionLocal() as s:
        verdict = await event_dedup.check_event(
            s, title="Что-то новое", summary="саммари", ranker=unavailable,
        )
    assert verdict.duplicate is False
    assert verdict.reason == "unavailable"


@pytest.mark.asyncio
async def test_verdict_points_at_the_post_that_already_covered_the_event():
    """Агент должен видеть, ЧТО совпало и где это вышло, — иначе «дубль» неотличим от произвола
    и он не может решить, брать ли другого кандидата."""
    await _reset()
    async with SessionLocal() as s:
        mid = await _message(s, "Тема", "https://ex.com/2")
        await create_post(
            s, text="т", target="@ch", status="posted", message_ids=[mid],
            external_id="70", summary="s", topics=[],
        )
        verdict = await event_dedup.check_event(
            s, source_message_ids=[mid], title="Тема", summary="s", ranker=_no_vector_matches,
        )
    assert verdict.duplicate is True
    assert verdict.matched_post_url == "https://t.me/ch/70"


async def test_live_ranker_says_unavailable_when_there_is_no_embedding_provider(monkeypatch):
    """Граница: без embedding-провайдера ranker обязан вернуть None (недоступно), а не [] —
    пустой список означал бы «похожих постов нет» и тихо снял бы защиту от повтора."""
    from app.services import embeddings

    async def no_provider(_session):
        return None

    monkeypatch.setattr(embeddings, "get_embedding_provider", no_provider)
    ranker = event_dedup.live_ranker(None)
    assert await ranker("текст", 10) is None


async def test_live_ranker_says_unavailable_when_qdrant_is_down(monkeypatch):
    """Граница: Qdrant лежит → None, а не «дублей нет»."""
    from app.services import embeddings, vector_store

    async def provider(_session):
        return _FakeProvider()

    async def embed(_client, _provider, texts):
        return [[0.1, 0.2] for _ in texts]

    class _Down:
        async def query_points(self, **_kw):
            raise RuntimeError("qdrant down")

    monkeypatch.setattr(embeddings, "get_embedding_provider", provider)
    monkeypatch.setattr(embeddings, "embed_texts", embed)
    monkeypatch.setattr(vector_store, "get_client", lambda: _Down())
    ranker = event_dedup.live_ranker(None)
    assert await ranker("текст", 10) is None


class _FakeProvider:
    provider_type = "openai_compat"
    model = "text-embedding-3-small"


async def _no_vector_matches(_text: str, _limit: int):
    return []
