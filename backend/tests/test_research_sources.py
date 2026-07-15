"""Нормализация исследованных веб-источников: запрет Telegram-URL, дедуп доменов,
компактный кликабельный footer для аудитории."""
from app.services.research_sources import normalize_sources, render_source_footer


def test_normalize_sources_rejects_telegram_and_deduplicates_domains():
    raw = [
        {"url": "https://example.com/a", "title": "Primary", "kind": "primary"},
        {"url": "https://example.com/b", "title": "Duplicate domain", "kind": "independent"},
        {"url": "https://t.me/source/1", "title": "TG", "kind": "independent"},
    ]
    result = normalize_sources(raw)
    assert [x["url"] for x in result.sources] == ["https://example.com/a"]
    assert {e["code"] for e in result.errors} == {"duplicate_domain", "telegram_source"}


def test_render_source_footer_is_compact_and_clickable():
    text = render_source_footer([
        {"url": "https://anthropic.com/news/x", "title": "Anthropic", "kind": "primary"},
        {"url": "https://wired.com/story/x", "title": "WIRED", "kind": "independent"},
    ])
    assert text == "Источники: [Anthropic](https://anthropic.com/news/x) · [WIRED](https://wired.com/story/x)"
