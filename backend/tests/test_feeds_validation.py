"""Серверная валидация фидов (pydantic-схемы): формат url и trim — единая точка для create/update.
Раньше формат проверял только фронт → через API можно было записать мусорный url (падал бы поллер)."""
import pytest
from pydantic import ValidationError

from app.schemas.feed import FeedCreate, FeedUpdate


def test_create_rejects_garbage_url():
    """Не-http(s) url → 422 (FastAPI поднимет из ValidationError)"""
    for bad in ("мусор", "ftp://x/feed", "www.example.com/rss", ""):
        with pytest.raises(ValidationError):
            FeedCreate(url=bad)


def test_create_accepts_http_and_https_with_trim():
    f = FeedCreate(url="  https://hnrss.org/frontpage  ", title="  HN  ")
    assert f.url == "https://hnrss.org/frontpage"
    assert f.title == "HN"
    assert FeedCreate(url="http://example.com/rss").url == "http://example.com/rss"


def test_update_validates_url_when_present():
    """PATCH: незаданный url не трогаем; заданный — валидируем и trim'им (раньше setattr «как есть»)"""
    assert FeedUpdate().url is None
    assert FeedUpdate(url=" https://x.io/feed ").url == "https://x.io/feed"
    with pytest.raises(ValidationError):
        FeedUpdate(url="not-a-url")


def test_update_trims_title():
    assert FeedUpdate(title="  Название  ").title == "Название"
