"""run_speech_test: живая проверка speech-провайдера встроенным аудио-сэмплом (граница httpx — фейк).
Multipart на /audio/transcriptions, распознанный текст → content."""
import types
from datetime import datetime, timezone

from app.services import quota_monitor


class _Resp:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text
        self.headers = {}

    def json(self):
        return self._payload


class _Client:
    def __init__(self, resp):
        self._resp = resp
        self.calls = []

    async def post(self, url, files, data, headers, timeout):
        self.calls.append({"url": url, "files": files, "data": data, "headers": headers})
        return self._resp


def _provider():
    return types.SimpleNamespace(
        provider_type="groq", model="whisper-large-v3",
        api_key="sk-x", base_url="https://api.groq.com/openai/v1", extra_params={},
    )


async def test_run_speech_test_ok_returns_transcript():
    client = _Client(_Resp(200, payload={"text": "проверка связи"}, text='{"text":"проверка связи"}'))
    now = datetime.now(timezone.utc)
    result, probe = await quota_monitor.run_speech_test(client, _provider(), now)
    assert result["ok"] is True
    assert result["kind"] == "speech"
    assert result["content"] == "проверка связи"
    call = client.calls[0]
    assert call["url"].endswith("/audio/transcriptions")
    assert call["data"] == {"model": "whisper-large-v3"}
    assert "file" in call["files"]
    assert call["headers"] == {"Authorization": "Bearer sk-x"}


async def test_run_speech_test_empty_text_not_ok():
    client = _Client(_Resp(200, payload={"text": ""}, text='{"text":""}'))
    result, _ = await quota_monitor.run_speech_test(client, _provider(), datetime.now(timezone.utc))
    assert result["ok"] is False
    assert result["error"]


async def test_run_speech_test_http_error_not_ok():
    client = _Client(_Resp(429, payload=None, text="rate limited"))
    result, probe = await quota_monitor.run_speech_test(client, _provider(), datetime.now(timezone.utc))
    assert result["ok"] is False
    assert result["status_code"] == 429
    assert result["_bodies"][1] == "rate limited"
