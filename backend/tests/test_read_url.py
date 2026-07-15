"""read_url: cloak-фетч + trafilatura-экстракт + httpx-фолбэк.

Границы (браузер cloak / сеть httpx) — фейки; извлечение статьи проверяем на чистом ядре.
Стиль как в остальных тестах тулов (мок только на границах, русские assert).
"""
import pytest

_ARTICLE_HTML = """
<html><head><title>Заголовок тестовой статьи</title></head>
<body><article>
<h1>Заголовок тестовой статьи</h1>
<p>Компания представила новую модель, которая обрабатывает запросы значительно быстрее предыдущего
поколения и потребляет меньше памяти. Разработчики отмечают, что архитектура была переработана с нуля.</p>
<p>По словам инженеров, ключевое улучшение — новый механизм кэширования, снижающий задержку в среднем
на сорок процентов на реальных нагрузках. Публичный релиз запланирован на следующий квартал.</p>
</article></body></html>
"""


def _patch_record(monkeypatch):
    """Заглушить запись last_used_at (граница БД в @tool-обёртке) и SSRF-DNS-гард (граница сети)."""
    from app.mcp import registry
    from app.services import net_guard

    async def _noop(_name):
        return None

    async def _guard_ok(_url):
        return None

    monkeypatch.setattr(registry, "_record_usage", _noop)
    monkeypatch.setattr(net_guard, "assert_public_url_async", _guard_ok)


def test_extract_article_parses_title_and_text():
    """Чистое ядро извлекает заголовок и текст статьи из HTML"""
    from app.mcp.tools.read_url import _extract_article

    res = _extract_article(_ARTICLE_HTML, "https://example.com/a")
    assert res["ok"] is True
    assert res["title"] == "Заголовок тестовой статьи"
    assert "механизм кэширования" in res["text"]
    assert res["url"] == "https://example.com/a"


def test_extract_article_caps_text_and_flags_truncation():
    """Длинная статья режется до 6000 символов с честным text_truncated=true;
    короткая — без обрезки (text_truncated=false)"""
    from app.mcp.tools.read_url import _extract_article

    para = "<p>" + "Очень длинное предложение про модель и кэширование. " * 20 + "</p>"
    long_html = f"<html><body><article><h1>З</h1>{para * 20}</article></body></html>"
    res = _extract_article(long_html, "https://example.com/long")
    assert res["ok"] is True
    assert len(res["text"]) == 6000
    assert res["text_truncated"] is True

    short = _extract_article(_ARTICLE_HTML, "https://example.com/a")
    assert short["text_truncated"] is False


def test_extract_article_empty_html_is_error():
    """Пустая/непарсибельная страница → честная ошибка, а не пустой текст"""
    from app.mcp.tools.read_url import _extract_article

    res = _extract_article("<html><body></body></html>", "https://example.com/a")
    assert res["ok"] is False
    assert "извлечь" in res["error"]


@pytest.mark.asyncio
async def test_read_url_telegram_guard_does_not_fetch(monkeypatch):
    """t.me-ссылка отбивается БЕЗ фетча (ни cloak, ни httpx не зовём)"""
    from app.mcp.tools import read_url as m

    _patch_record(monkeypatch)

    async def _boom(_url):
        raise AssertionError("фетчер не должен вызываться для t.me")

    monkeypatch.setattr(m, "_fetch_cloak", _boom)
    monkeypatch.setattr(m, "_fetch_httpx", _boom)
    res = await m.read_url("https://t.me/somechannel/123")
    assert res["ok"] is False
    assert "телеграм" in res["error"].lower()


@pytest.mark.asyncio
async def test_read_url_blocks_private_address(monkeypatch):
    """SSRF: приватный/loopback адрес отбивается ДО фетча (реальный гард, IP-литерал без DNS)."""
    from app.mcp import registry
    from app.mcp.tools import read_url as m

    async def _noop(_name):
        return None

    async def _boom(_url):
        raise AssertionError("фетчер не должен вызываться для приватного адреса")

    monkeypatch.setattr(registry, "_record_usage", _noop)
    monkeypatch.setattr(m, "_fetch_cloak", _boom)
    monkeypatch.setattr(m, "_fetch_httpx", _boom)
    res = await m.read_url("http://169.254.169.254/latest/meta-data/")
    assert res["ok"] is False
    assert "заблокирован" in res["error"].lower()


@pytest.mark.asyncio
async def test_read_url_prefers_cloak(monkeypatch):
    """Cloak доступен → читаем его HTML, httpx даже не трогаем"""
    from app.mcp.tools import read_url as m

    _patch_record(monkeypatch)

    async def _cloak(_url):
        return _ARTICLE_HTML

    async def _boom(_url):
        raise AssertionError("httpx не должен вызываться, если cloak отдал HTML")

    monkeypatch.setattr(m, "_fetch_cloak", _cloak)
    monkeypatch.setattr(m, "_fetch_httpx", _boom)
    res = await m.read_url("https://example.com/a")
    assert res["ok"] is True
    assert res["title"] == "Заголовок тестовой статьи"


@pytest.mark.asyncio
async def test_read_url_falls_back_to_httpx_when_cloak_down(monkeypatch):
    """Cloak недоступен (None) → добираем httpx-страховкой"""
    from app.mcp.tools import read_url as m

    _patch_record(monkeypatch)

    async def _cloak_down(_url):
        return None

    async def _httpx(_url):
        return _ARTICLE_HTML

    monkeypatch.setattr(m, "_fetch_cloak", _cloak_down)
    monkeypatch.setattr(m, "_fetch_httpx", _httpx)
    res = await m.read_url("https://example.com/a")
    assert res["ok"] is True
    assert "механизм кэширования" in res["text"]


@pytest.mark.asyncio
async def test_read_url_both_down_is_error(monkeypatch):
    """И cloak, и httpx недоступны → честная ошибка про недоступность"""
    from app.mcp.tools import read_url as m

    _patch_record(monkeypatch)

    async def _none(_url):
        return None

    monkeypatch.setattr(m, "_fetch_cloak", _none)
    monkeypatch.setattr(m, "_fetch_httpx", _none)
    res = await m.read_url("https://example.com/a")
    assert res["ok"] is False
    assert "не удалось скачать" in res["error"]


_OG_HTML = (
    '<html><head><meta property="og:image" content="https://cdn.example.com/lead.jpg">'
    "<title>Заголовок тестовой статьи</title></head><body><article>"
    "<h1>Заголовок тестовой статьи</h1>"
    "<p>Компания представила новую модель, которая обрабатывает запросы значительно быстрее "
    "предыдущего поколения и потребляет меньше памяти. Архитектура переработана с нуля.</p>"
    "<p>Ключевое улучшение — новый механизм кэширования, снижающий задержку в среднем на сорок "
    "процентов на реальных нагрузках. Публичный релиз запланирован на следующий квартал.</p>"
    "</article></body></html>"
)


@pytest.mark.asyncio
async def test_read_url_include_image_returns_local_media_path(monkeypatch):
    """include_image=true: read_url извлекает og:image, скачивает медиа и выдаёт research_ref (e2e — нужна БД)."""
    from app.mcp.tools import read_url as read_url_module

    _patch_record(monkeypatch)

    async def fake_article_html(_url):
        return _OG_HTML

    async def fake_download(url, *, media_dir, max_bytes=8_000_000):
        return "/media/web_abc/0.jpg"

    monkeypatch.setattr(read_url_module, "_fetch_cloak", fake_article_html)
    monkeypatch.setattr(read_url_module, "download_article_image", fake_download)
    result = await read_url_module.read_url("https://example.com/story", include_image=True)
    assert result["image_url"] == "https://cdn.example.com/lead.jpg"
    assert result["media_path"] == "/media/web_abc/0.jpg"
    assert result["research_ref"]
