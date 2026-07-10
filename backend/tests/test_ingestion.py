"""Тесты pure-логики приёма события → поля messages."""
from datetime import datetime, timezone

from app.services.ingestion import ingest_fields, should_ingest
from app.telegram.normalize import content_hash


def test_should_ingest_channels_with_text_or_media():
    """Берём каналы с непустым текстом ИЛИ с медиа (даже без подписи)"""
    assert should_ingest(True, "новость") is True
    assert should_ingest(False, "новость") is False, "не-канал — мимо"
    assert should_ingest(True, "   ") is False, "пустой текст без медиа — мимо"
    assert should_ingest(True, None) is False
    assert should_ingest(True, "", has_media=True) is True, "медиа без подписи — берём"


def test_ingest_fields_builds_row_with_hash_html_media():
    """ingest_fields собирает поля строки messages c hash, html и медиа-рефами"""
    received = datetime(2026, 6, 24, 10, 0, tzinfo=timezone.utc)
    media = [{"type": "photo", "src": "/api/v1/media/5_10/0.jpg"}]
    fields = ingest_fields(
        message_id=10,
        text="Новость дня\nтело",
        channel_title="Хабр",
        username="habr",
        channel_id=555,
        received_at=received,
        html="<b>Новость дня</b>\nтело",
        media=media,
    )
    assert fields["channel_key"] == "tg:habr"
    assert fields["title"] == "Новость дня"
    assert fields["url"] == "https://t.me/habr/10"
    assert fields["html"] == "<b>Новость дня</b>\nтело"
    assert fields["media"] == media
    assert fields["received_at"] == received
    assert fields["hash"] == content_hash("Новость дня", fields["text"], fields["url"])


def test_ingest_fields_same_message_same_hash():
    """Один и тот же пост даёт одинаковый hash → дедуп сработает"""
    received = datetime(2026, 6, 24, 10, 0, tzinfo=timezone.utc)
    kwargs = dict(message_id=1, text="t", channel_title="C", username="c", channel_id=5, received_at=received)
    assert ingest_fields(**kwargs)["hash"] == ingest_fields(**kwargs)["hash"]
