"""Тесты boundary-логики AccountListener._handle с фейковым событием (без сети)."""
from app.telegram.listener import AccountListener


class FakeMsg:
    def __init__(self, text):
        self.message = text


class FakeChat:
    def __init__(self, username="habr", title="Хабр", chat_id=555):
        self.username = username
        self.title = title
        self.id = chat_id


class FakeEvent:
    def __init__(self, is_channel, text, chat):
        self.is_channel = is_channel
        self.message = FakeMsg(text)
        self.chat = chat


def _listener(captured):
    # __new__ минует __init__ (не трогаем load_bundle/Telethon) — тестируем только _handle.
    lst = AccountListener.__new__(AccountListener)
    lst._account = "ACC"

    async def on_message(account, event, chat):
        captured.append((account, chat))

    lst._on_message = on_message
    return lst


async def test_handle_ingests_channel_message_with_text():
    """Сообщение из канала с текстом → on_message вызывается с чатом"""
    captured = []
    lst = _listener(captured)
    await lst._handle(FakeEvent(True, "новость дня", FakeChat()))
    assert len(captured) == 1
    assert captured[0][0] == "ACC"
    assert captured[0][1].username == "habr"


async def test_handle_skips_non_channel_and_empty():
    """Не-канал и пустой текст пропускаются"""
    captured = []
    lst = _listener(captured)
    await lst._handle(FakeEvent(False, "личка", FakeChat()))
    await lst._handle(FakeEvent(True, "   ", FakeChat()))
    assert captured == []


async def test_handle_skips_album_part():
    """Сообщение с grouped_id (часть альбома) пропускается — его обработает Album-хендлер"""
    captured = []
    lst = _listener(captured)
    ev = FakeEvent(True, "часть альбома", FakeChat())
    ev.message.grouped_id = 555  # маркер медиа-группы
    await lst._handle(ev)
    assert captured == [], "часть альбома не должна ингеститься через NewMessage"
