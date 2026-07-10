"""Тесты SSE: формат кадра и генератор стрима (без БД, через инъекции)."""
from app.services.sse import format_frame, message_event_stream, sse_headers


def test_format_frame_message_and_heartbeat():
    """message-кадр и heartbeat-комментарий в правильном SSE-формате"""
    assert format_frame("message", '{"a":1}') == 'event: message\ndata: {"a":1}\n\n'
    assert format_frame(None, "keepalive") == ": keepalive\n\n"


def test_sse_headers_forbid_compression():
    """SSE-ответ помечен no-transform — иначе Next/nginx сожмёт и забуферит поток, лайв-лента зависнет"""
    h = sse_headers()
    assert "no-transform" in h["Cache-Control"]
    assert h["X-Accel-Buffering"] == "no"


class FakeRow:
    def __init__(self, row_id, title):
        self.id = row_id
        self.title = title


async def test_message_event_stream_emits_connected_message_keepalive():
    """Генератор шлёт connected → message (для новых) → keepalive (когда пусто)"""
    calls = {"n": 0}

    async def fetch_since(_cursor):
        calls["n"] += 1
        return [FakeRow(1, "новость")] if calls["n"] == 1 else []

    async def not_disconnected():
        return False

    async def no_sleep(_):
        return None

    frames = []
    async for frame in message_event_stream(
        is_disconnected=not_disconnected,
        fetch_since=fetch_since,
        serialize=lambda r: {"id": str(r.id), "title": r.title},
        initial_cursor=None,
        interval=1,
        max_seconds=2,
        sleep=no_sleep,
    ):
        frames.append(frame)

    assert frames[0] == ": connected\n\n"
    assert any(f.startswith("event: message\n") and "новость" in f for f in frames), "новое сообщение должно уйти кадром"
    assert any(f == ": keepalive\n\n" for f in frames), "при пустом опросе — heartbeat"


async def test_message_event_stream_stops_on_disconnect():
    """При обрыве клиента генератор завершается"""
    async def disconnected():
        return True

    async def no_sleep(_):
        return None

    frames = [f async for f in message_event_stream(
        is_disconnected=disconnected,
        fetch_since=lambda c: (_ for _ in ()).throw(AssertionError("не должно опрашивать при обрыве")),
        serialize=lambda r: {},
        initial_cursor=None,
        interval=1,
        max_seconds=10,
        sleep=no_sleep,
    )]
    assert frames == [": connected\n\n"], "только connected, затем стоп"
