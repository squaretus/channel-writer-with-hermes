"""Тесты границы TG-бота (разбор ответа Bot API). Мок только на httpx-границе."""
import pytest

from app.telegram import bot


class _FakeResp:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


class _FakeClient:
    def __init__(self, data, calls=None):
        self._data = data
        self._calls = calls if calls is not None else []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, json=None, data=None, files=None):
        self._calls.append({"url": url, "json": json, "data": data, "files": files})
        return _FakeResp(self._data)


async def test_send_message_returns_external_id(monkeypatch):
    """ok=true → возвращаем external message_id строкой"""
    monkeypatch.setattr(
        bot.httpx, "AsyncClient", lambda **k: _FakeClient({"ok": True, "result": {"message_id": 42}})
    )
    assert await bot.send_message("token", "@chan", "<b>hi</b>") == "42"


async def test_send_message_plain_omits_parse_mode(monkeypatch):
    """parse_mode=None → в payload нет parse_mode (сырой текст модели без HTML-парсинга)"""
    calls: list = []
    monkeypatch.setattr(
        bot.httpx, "AsyncClient",
        lambda **k: _FakeClient({"ok": True, "result": {"message_id": 7}}, calls),
    )
    await bot.send_message("token", "@chan", "текст с < и &", parse_mode=None)
    assert "parse_mode" not in calls[0]["json"]


async def test_send_message_raises_on_api_error(monkeypatch):
    """ok=false → RuntimeError с описанием ошибки"""
    monkeypatch.setattr(
        bot.httpx, "AsyncClient", lambda **k: _FakeClient({"ok": False, "description": "chat not found"})
    )
    with pytest.raises(RuntimeError, match="chat not found"):
        await bot.send_message("token", "@chan", "hi")


async def test_send_photo_uploads_file_with_caption(monkeypatch, tmp_path):
    """Фото шлётся multipart (files=photo), подпись — в data.caption, вернём message_id"""
    calls: list = []
    monkeypatch.setattr(
        bot.httpx, "AsyncClient",
        lambda **k: _FakeClient({"ok": True, "result": {"message_id": 99}}, calls),
    )
    img = tmp_path / "0.jpg"
    img.write_bytes(b"\xff\xd8\xff\x00jpegbytes")
    external_id = await bot.send_photo("token", "-100", str(img), caption="подпись")
    assert external_id == "99"
    assert "sendPhoto" in calls[0]["url"]
    assert "photo" in calls[0]["files"]
    assert calls[0]["data"]["caption"] == "подпись"


async def test_send_photo_truncates_long_caption(monkeypatch, tmp_path):
    """caption у Telegram ≤1024 симв. — режем длинный текст"""
    calls: list = []
    monkeypatch.setattr(
        bot.httpx, "AsyncClient",
        lambda **k: _FakeClient({"ok": True, "result": {"message_id": 1}}, calls),
    )
    img = tmp_path / "0.jpg"
    img.write_bytes(b"x")
    await bot.send_photo("token", "-100", str(img), caption="я" * 2000)
    assert len(calls[0]["data"]["caption"]) == 1024


# --- md_to_html: разметка модели → Telegram HTML ---

def test_md_to_html_bold_and_italic():
    """**жирный** → <b>, *курсив* → <i> (двойные звёзды раньше одиночных)"""
    assert bot.md_to_html("**HalluSquatting**") == "<b>HalluSquatting</b>"
    assert bot.md_to_html("*как это работает*") == "<i>как это работает</i>"


def test_md_to_html_escapes_html_special_chars():
    """< > & экранируются — иначе Telegram HTML-парсер сломается или это инъекция"""
    assert bot.md_to_html("5 < 10 & a > b") == "5 &lt; 10 &amp; a &gt; b"


def test_md_to_html_link_and_code():
    """[текст](url) → <a href>, `код` → <code>"""
    assert bot.md_to_html("[тут](https://x.io/a)") == '<a href="https://x.io/a">тут</a>'
    assert bot.md_to_html("ставит `reverse shell`") == "ставит <code>reverse shell</code>"


def test_md_to_html_leaves_underscores_and_lone_star():
    """snake_case не трогаем (нет правил на _), одиночная * без пары остаётся как есть"""
    assert bot.md_to_html("some_var_name") == "some_var_name"
    assert bot.md_to_html("5 * 3 = 15") == "5 * 3 = 15"


def test_md_to_html_headings():
    """## Заголовок → <b>Заголовок</b>"""
    assert bot.md_to_html("## Как это работает") == "<b>Как это работает</b>"


# --- send_post: маршрутизация длина/картинка ---

def _capture(monkeypatch, telegraph=None):
    """Мокает send_photo/send_message + upload_image_public. telegraph=None → фолбэк (два сообщения)."""
    calls: list = []

    async def fake_photo(token, chat, path, *, caption="", parse_mode=None):
        calls.append(("photo", caption, parse_mode))
        return "photo_id"

    async def fake_message(token, chat, text, *, disable_preview=False, parse_mode="HTML", link_preview_url=None):
        calls.append(("message", text, parse_mode, link_preview_url))
        return "msg_id"

    async def fake_telegraph(path):
        return telegraph

    monkeypatch.setattr(bot, "send_photo", fake_photo)
    monkeypatch.setattr(bot, "send_message", fake_message)
    monkeypatch.setattr(bot, "upload_image_public", fake_telegraph)
    return calls


async def test_send_post_short_with_media_single_photo(monkeypatch, tmp_path):
    """Короткий пост с картинкой → одно фото+подпись (HTML), без отдельного текста"""
    calls = _capture(monkeypatch)
    img = tmp_path / "0.jpg"
    img.write_bytes(b"x")
    ext = await bot.send_post("t", "-100", "**Привет** канал", media_path=str(img))
    assert ext.main_id == "photo_id" and ext.photo_id == "photo_id"  # фото+подпись = одно сообщение
    assert [c[0] for c in calls] == ["photo"]
    assert calls[0][1] == "<b>Привет</b> канал" and calls[0][2] == "HTML"


async def test_send_post_long_with_media_uses_telegraph_preview(monkeypatch, tmp_path):
    """Длинный пост (>1024) с картинкой → ОДНО сообщение: текст + картинка сверху через telegra.ph-превью"""
    calls = _capture(monkeypatch, telegraph="https://telegra.ph/file/abc.jpg")
    img = tmp_path / "0.jpg"
    img.write_bytes(b"x")
    long_text = "**Заголовок**\n\n" + "а" * 1200
    ext = await bot.send_post("t", "-100", long_text, media_path=str(img))
    assert ext.main_id == "msg_id" and ext.photo_id is None
    assert ext.preview_url == "https://telegra.ph/file/abc.jpg"
    assert [c[0] for c in calls] == ["message"]  # ровно одно сообщение
    assert calls[0][3] == "https://telegra.ph/file/abc.jpg"  # link_preview_url проставлен
    assert "<b>Заголовок</b>" in calls[0][1] and len(calls[0][1]) > 1024  # полный текст, не обрезан


async def test_send_post_long_with_media_fallback_two_messages(monkeypatch, tmp_path):
    """telegra.ph недоступен → фолбэк: фото отдельным сообщением + полный текст (не режем)"""
    calls = _capture(monkeypatch, telegraph=None)
    img = tmp_path / "0.jpg"
    img.write_bytes(b"x")
    long_text = "**Заголовок**\n\n" + "а" * 1200
    ext = await bot.send_post("t", "-100", long_text, media_path=str(img))
    assert ext.main_id == "msg_id" and ext.photo_id == "photo_id"  # два разных сообщения
    assert [c[0] for c in calls] == ["photo", "message"]
    assert calls[0][1] == ""  # фото без подписи
    assert "<b>Заголовок</b>" in calls[1][1] and len(calls[1][1]) > 1024


async def test_send_post_no_media_sends_message(monkeypatch):
    """Без картинки → просто текстом с HTML"""
    calls = _capture(monkeypatch)
    ext = await bot.send_post("t", "-100", "*важно*", media_path=None)
    assert ext.main_id == "msg_id" and ext.photo_id is None  # без картинки
    assert [c[0] for c in calls] == ["message"]
    assert calls[0][1] == "<i>важно</i>" and calls[0][2] == "HTML"


async def test_delete_message_ok(monkeypatch):
    """ok=true → True, message_id уходит числом в payload"""
    calls: list = []
    monkeypatch.setattr(
        bot.httpx, "AsyncClient", lambda **k: _FakeClient({"ok": True, "result": True}, calls)
    )
    assert await bot.delete_message("token", "-100123", "42") is True
    assert "deleteMessage" in calls[0]["url"]
    assert calls[0]["json"]["message_id"] == 42


async def test_delete_message_raises_on_api_error(monkeypatch):
    """ok=false (напр. сообщение старше 48ч) → RuntimeError с описанием"""
    monkeypatch.setattr(
        bot.httpx, "AsyncClient",
        lambda **k: _FakeClient({"ok": False, "description": "message can't be deleted"}),
    )
    with pytest.raises(RuntimeError, match="can't be deleted"):
        await bot.delete_message("token", "-100", 5)


async def test_edit_message_text_ok(monkeypatch):
    """editMessageText: ok=true → True, text и message_id в payload"""
    calls: list = []
    monkeypatch.setattr(
        bot.httpx, "AsyncClient", lambda **k: _FakeClient({"ok": True, "result": {}}, calls)
    )
    assert await bot.edit_message_text("token", "-100", 12, "<b>new</b>") is True
    assert "editMessageText" in calls[0]["url"]
    assert calls[0]["json"]["message_id"] == 12 and calls[0]["json"]["text"] == "<b>new</b>"


async def test_edit_post_text_message(monkeypatch):
    """Пост-текст: editMessageText проходит с первого раза, разметка → HTML"""
    calls: list = []

    async def fake_text(token, chat, mid, text, *, parse_mode="HTML", link_preview_url=None):
        calls.append(("text", text, parse_mode))
        return True

    async def fake_caption(token, chat, mid, caption, *, parse_mode="HTML"):
        calls.append(("caption", caption, parse_mode))
        return True

    monkeypatch.setattr(bot, "edit_message_text", fake_text)
    monkeypatch.setattr(bot, "edit_message_caption", fake_caption)
    await bot.edit_post("t", "-100", 5, "**жирный** пост")
    assert calls == [("text", "<b>жирный</b> пост", "HTML")]


async def test_edit_post_photo_caption_fallback(monkeypatch):
    """Фото+подпись: editMessageText падает («нет текста») → правим подпись (editMessageCaption)"""
    calls: list = []

    async def fake_text(token, chat, mid, text, *, parse_mode="HTML", link_preview_url=None):
        calls.append(("text", parse_mode))
        raise RuntimeError("there is no text in the message to edit")

    async def fake_caption(token, chat, mid, caption, *, parse_mode="HTML"):
        calls.append(("caption", caption, parse_mode))
        return True

    monkeypatch.setattr(bot, "edit_message_text", fake_text)
    monkeypatch.setattr(bot, "edit_message_caption", fake_caption)
    await bot.edit_post("t", "-100", 5, "*новая* подпись")
    assert calls[-1] == ("caption", "<i>новая</i> подпись", "HTML")


async def test_edit_message_media_uploads_new_photo(monkeypatch, tmp_path):
    """editMessageMedia: media JSON + файл attach://photo0, подпись внутри media-объекта"""
    calls: list = []
    monkeypatch.setattr(
        bot.httpx, "AsyncClient",
        lambda **k: _FakeClient({"ok": True, "result": {"message_id": 7}}, calls),
    )
    img = tmp_path / "new.jpg"
    img.write_bytes(b"\xff\xd8jpeg")
    assert await bot.edit_message_media("token", "-100", 7, str(img), caption="<b>подпись</b>") is True
    assert "editMessageMedia" in calls[0]["url"]
    assert "photo0" in calls[0]["files"]
    import json as _json
    media = _json.loads(calls[0]["data"]["media"])
    assert media["type"] == "photo" and media["media"] == "attach://photo0"
    assert media["caption"] == "<b>подпись</b>"


async def test_send_post_html_failure_falls_back_to_plain(monkeypatch):
    """Если HTML-отправка падает (кривая разметка) — шлём чистым текстом, пост не теряем"""
    calls: list = []

    async def fake_message(token, chat, text, *, disable_preview=False, parse_mode="HTML"):
        calls.append((text, parse_mode))
        if parse_mode == "HTML":
            raise RuntimeError("can't parse entities")
        return "plain_id"

    monkeypatch.setattr(bot, "send_message", fake_message)
    ext = await bot.send_post("t", "-100", "**битая", media_path=None)
    assert ext.main_id == "plain_id" and ext.photo_id is None
    assert calls[-1][1] is None  # финальная отправка — чистый текст
