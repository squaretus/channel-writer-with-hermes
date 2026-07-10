"""Тесты pure-логики MCP: путь картинки для MEDIA: и настоящая ссылка на пост."""
import os

from app.config import settings
from mcp_main import _channel_post_url, _media_path, _newest_image


def test_media_path_photo_maps_src_to_local_file():
    """src из БД (/api/v1/media/<dir>/<file>) → локальный путь <media_dir>/<dir>/<file>"""
    media = [{"type": "photo", "src": "/api/v1/media/5_10/0.jpg"}]
    assert _media_path(media) == f"{settings.media_dir.rstrip('/')}/5_10/0.jpg"


def test_media_path_takes_first_photo_only():
    """Берём только фото; video/file — превью-thumbnail, в канал не прикладываем"""
    media = [
        {"type": "video", "src": "/api/v1/media/5_11/thumb.jpg"},
        {"type": "photo", "src": "/api/v1/media/5_11/0.jpg"},
    ]
    assert _media_path(media) == f"{settings.media_dir.rstrip('/')}/5_11/0.jpg"


def test_media_path_none_without_photo():
    """Нет фото (пусто, только видео/файл, фото без src) → None (постим текстом)"""
    assert _media_path([]) is None
    assert _media_path(None) is None
    assert _media_path([{"type": "video", "src": "/api/v1/media/5_12/thumb.jpg"}]) is None
    assert _media_path([{"type": "photo"}]) is None


def test_channel_post_url_private_supergroup():
    """Приватный канал (-100…) → t.me/c/<id без -100>/<msg> (настоящая ссылка на НАШ пост)"""
    assert _channel_post_url("-1003980214874", "7") == "https://t.me/c/3980214874/7"


def test_channel_post_url_public_username():
    """Публичный канал (@name или name) → t.me/<name>/<msg>"""
    assert _channel_post_url("@mychan", "42") == "https://t.me/mychan/42"
    assert _channel_post_url("mychan", "42") == "https://t.me/mychan/42"


def test_channel_post_url_none_when_unresolvable():
    """Пусто или голый числовой id без -100 → None (не выдаём кривую ссылку)"""
    assert _channel_post_url("", "1") is None
    assert _channel_post_url("12345", "1") is None


def test_newest_image_picks_most_recent(tmp_path):
    """Из каталога с картинками берём самую свежую по mtime (последнее присланное владельцем фото)"""
    old = tmp_path / "old.jpg"
    old.write_bytes(b"x")
    os.utime(old, (1000, 1000))
    new = tmp_path / "new.png"
    new.write_bytes(b"y")
    os.utime(new, (2000, 2000))
    (tmp_path / "note.txt").write_bytes(b"z")  # не картинка — игнор
    assert _newest_image(str(tmp_path)) == str(new)


def test_newest_image_none_when_empty_or_missing(tmp_path):
    """Нет картинок / нет каталога → None (не подставляем ничего)"""
    assert _newest_image(str(tmp_path)) is None
    assert _newest_image(str(tmp_path / "does-not-exist")) is None


def test_msg_dict_exposes_recency_now_and_age():
    """_msg_dict отдаёт агенту сегодняшнюю дату (now) и возраст новости (age_days) — для проверки свежести"""
    import uuid
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    from mcp_main import _media_path  # noqa: F401 (keeps import parity)
    from app.mcp.helpers import _msg_dict

    m = SimpleNamespace(
        id=uuid.uuid4(), channel_title="ch", channel_key="k", source_type="rss",
        title="t", text="x", url="u", media=[],
        received_at=datetime.now(timezone.utc) - timedelta(days=5), status="pending",
    )
    d = _msg_dict(m)
    assert d["age_days"] == 5
    assert d["now"]  # ISO-строка сегодняшнего времени присутствует
