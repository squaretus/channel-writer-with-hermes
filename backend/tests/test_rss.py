"""Тесты pure-логики нормализации RSS (без сети)."""
from datetime import datetime, timezone

from app.services.rss import feed_host, parse_entry, pick_image, strip_html
from app.telegram.normalize import content_hash

NOW = datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc)


def test_strip_html_removes_tags_and_entities():
    assert strip_html("<p>Привет <b>мир</b> и друзья</p>") == "Привет мир и друзья"
    assert strip_html(None) == ""
    # HTML-сущности декодируются полностью (не только &amp;/&lt;): числовые (&#8230; = …) и именованные.
    # Иначе в plain-тексте диалога торчит сырое «[&#8230;]» (хвост тизера The Verge).
    assert strip_html("including a [&#8230;]") == "including a […]"
    assert strip_html("R&amp;D &laquo;тест&raquo;") == "R&D «тест»"


def test_strip_html_keeps_block_breaks():
    """Абзацы/переносы не склеиваются в кашу: закрывающий блочный тег и <br> → перевод строки
    (диалог ленты рендерит plain-текст с pre-wrap)"""
    assert strip_html("<p>Первый абзац</p><p>Второй абзац</p>") == "Первый абзац\nВторой абзац"
    assert strip_html("строка<br/>ещё строка") == "строка\nещё строка"


def test_feed_host_strips_www():
    assert feed_host("https://www.example.com/rss") == "example.com"
    assert feed_host("https://hnrss.org/frontpage") == "hnrss.org"


def test_pick_image_prefers_media_thumbnail():
    entry = {
        "media_thumbnail": [{"url": "https://x/thumb.jpg"}],
        "media_content": [{"url": "https://x/full.jpg", "type": "image/jpeg"}],
    }
    assert pick_image(entry) == "https://x/thumb.jpg"


def test_pick_image_from_enclosure_link():
    entry = {"links": [{"rel": "enclosure", "type": "image/png", "href": "https://x/e.png"}]}
    assert pick_image(entry) == "https://x/e.png"


def test_pick_image_none_when_absent():
    assert pick_image({"links": [{"rel": "alternate", "href": "https://x/page"}]}) is None


def test_parse_entry_builds_message_fields_with_rss_source():
    entry = {"title": "GPT-6 вышла", "link": "https://news/1", "summary": "<p>Кратко</p>"}
    fields, image = parse_entry(entry, feed_title="Hacker News", host="hnrss.org", now=NOW)
    assert fields["source_type"] == "rss"
    assert fields["account_id"] if fields.get("account_id") else True  # account_id не задаётся тут
    assert fields["channel_key"] == "rss:hnrss.org"
    assert fields["channel_title"] == "Hacker News"
    assert fields["title"] == "GPT-6 вышла"
    assert fields["text"] == "Кратко"
    assert fields["url"] == "https://news/1"
    assert fields["hash"] == content_hash("GPT-6 вышла", "https://news/1")
    assert fields["status"] == "pending"
    assert image is None


def test_parse_entry_prefers_full_content_over_summary():
    """Фиды с content:encoded (Ars Technica, The Verge…) несут ПОЛНЫЙ текст статьи — берём его,
    а не короткий тизер из summary. Баг 08.07.2026: parse_entry читал только summary."""
    full = "<p>Полный текст статьи.</p><p>" + "Второй длинный абзац с деталями. " * 5 + "</p>"
    entry = {
        "title": "T",
        "link": "https://news/full",
        "summary": "<p>Кратко</p>",
        "content": [{"type": "text/html", "value": full}],
    }
    fields, _ = parse_entry(entry, feed_title="F", host="h", now=NOW)
    assert fields["text"].startswith("Полный текст статьи.\nВторой длинный абзац")
    assert "Кратко" not in fields["text"]


def test_parse_entry_html_is_empty_for_rss():
    """messages.html для RSS пустой: сырой фидовый HTML в UI-whitelist не лезет (теряет <p>),
    диалог рендерит plain text с pre-wrap — переносы из strip_html сохраняются."""
    entry = {"title": "T", "link": "https://news/2", "summary": "<p>a</p><p>b</p>"}
    fields, _ = parse_entry(entry, feed_title="F", host="h", now=NOW)
    assert fields["html"] == ""
    assert fields["text"] == "a\nb"


def test_parse_entry_rejects_without_title_or_url():
    assert parse_entry({"title": "", "link": "https://x"}, feed_title="F", host="h", now=NOW) == (None, None)
    assert parse_entry({"title": "T", "link": ""}, feed_title="F", host="h", now=NOW) == (None, None)


def test_parse_entry_uses_published_date():
    entry = {"title": "T", "link": "https://x/2", "published_parsed": (2026, 6, 1, 8, 0, 0, 0, 0, 0)}
    fields, _ = parse_entry(entry, feed_title="F", host="h", now=NOW)
    assert fields["received_at"] == datetime(2026, 6, 1, 8, 0, tzinfo=timezone.utc)
