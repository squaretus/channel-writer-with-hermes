"""Нормализация исследованных веб-источников: запрет Telegram-URL, дедуп доменов,
компактный кликабельный footer для аудитории."""
from app.services.research_sources import canonical_url, normalize_sources, render_source_footer


def test_normalize_sources_rejects_telegram_and_deduplicates_domains():
    raw = [
        {"url": "https://example.com/a", "title": "Primary", "kind": "primary"},
        {"url": "https://example.com/b", "title": "Duplicate domain", "kind": "independent"},
        {"url": "https://t.me/source/1", "title": "TG", "kind": "independent"},
    ]
    result = normalize_sources(raw)
    assert [x["url"] for x in result.sources] == ["https://example.com/a"]
    assert {e["code"] for e in result.errors} == {"duplicate_domain", "telegram_source"}


def test_canonical_url_collapses_the_same_article_behind_tracking_and_amp():
    """Одна статья, пришедшая тремя путями (utm-хвост, amp-зеркало, www+якорь), — один ключ:
    иначе event-дедуп не увидит повтор того же материала с другого агрегатора."""
    plain = canonical_url("https://www.wired.com/story/ai-thing/")
    assert canonical_url("https://wired.com/story/ai-thing?utm_source=tw&utm_medium=social") == plain
    assert canonical_url("https://wired.com/story/ai-thing/amp/") == plain
    assert canonical_url("https://WIRED.com/story/ai-thing/#intro") == plain


def test_canonical_url_keeps_meaningful_query_and_distinguishes_articles():
    """Чистим только трекинг: id статьи в query — часть адреса, разные статьи не должны схлопнуться."""
    assert canonical_url("https://example.com/news?id=42&utm_campaign=x") == "https://example.com/news?id=42"
    assert canonical_url("https://example.com/a") != canonical_url("https://example.com/b")


def test_render_source_footer_is_compact_and_clickable():
    text = render_source_footer([
        {"url": "https://anthropic.com/news/x", "title": "Anthropic", "kind": "primary"},
        {"url": "https://wired.com/story/x", "title": "WIRED", "kind": "independent"},
    ])
    assert text == "Источники: [Anthropic](https://anthropic.com/news/x) · [WIRED](https://wired.com/story/x)"
