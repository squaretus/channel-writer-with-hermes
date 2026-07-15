"""web_media: извлечение ведущей картинки из OG/Twitter-меты и распознавание формата по magic bytes."""
from app.services.web_media import _ext_for, extract_image_url


def test_extract_image_prefers_open_graph_and_resolves_relative_url():
    html = '<meta property="og:image" content="/img/lead.jpg"><meta name="twitter:image" content="/img/other.jpg">'
    assert extract_image_url(html, "https://example.com/story") == "https://example.com/img/lead.jpg"


def test_extract_image_falls_back_to_twitter_and_returns_none_without_meta():
    tw = '<meta name="twitter:image" content="https://cdn.example.com/x.png">'
    assert extract_image_url(tw, "https://example.com/story") == "https://cdn.example.com/x.png"
    assert extract_image_url("<html><body>no image</body></html>", "https://example.com/story") is None


def test_ext_for_accepts_raster_and_rejects_svg_gif_html():
    assert _ext_for(b"\xff\xd8\xff\xe0") == "jpg"
    assert _ext_for(b"\x89PNG\r\n\x1a\n") == "png"
    assert _ext_for(b"RIFF\x00\x00\x00\x00WEBP") == "webp"
    assert _ext_for(b"GIF89a") is None
    assert _ext_for(b"<svg xmlns=") is None
    assert _ext_for(b"<!DOCTYPE html>") is None
