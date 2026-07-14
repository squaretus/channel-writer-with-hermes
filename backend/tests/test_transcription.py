"""transcription: распознавание аудио через OpenAI-совместимый /audio/transcriptions (граница
httpx — фейк). Тело — multipart (files=file, data=model+extra_params), НЕ json."""
import types

from app.services import transcription


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _Client:
    def __init__(self, payload):
        self._payload = payload
        self.calls = []

    async def post(self, url, files, data, headers, timeout):
        self.calls.append({"url": url, "files": files, "data": data, "headers": headers})
        return _Resp(self._payload)


def _provider(extra_params=None, api_key="sk-x"):
    return types.SimpleNamespace(
        provider_type="openai_compat", model="whisper-large-v3",
        api_key=api_key, base_url="https://api.groq.com/openai/v1",
        extra_params=extra_params or {},
    )


def test_build_transcription_data_merges_extra_params():
    """extra_params провайдера (напр. language='ru') попадают в form-data; model/file — нельзя."""
    p = _provider({"language": "ru", "temperature": 0.0, "model": "HACK", "file": "HACK"})
    data = transcription.build_transcription_data(p)
    assert data["model"] == "whisper-large-v3"
    assert data["language"] == "ru"
    assert data["temperature"] == 0.0
    assert "file" not in data


def test_build_transcription_data_no_extra():
    assert transcription.build_transcription_data(_provider()) == {"model": "whisper-large-v3"}


async def test_transcribe_audio_returns_text_multipart():
    client = _Client({"text": "привет мир"})
    text = await transcription.transcribe_audio(
        client, _provider({"language": "ru"}), b"\x00\x01ogg", "voice.ogg", "audio/ogg"
    )
    assert text == "привет мир"
    call = client.calls[0]
    assert call["url"].endswith("/audio/transcriptions")
    assert call["data"] == {"model": "whisper-large-v3", "language": "ru"}
    assert call["files"]["file"] == ("voice.ogg", b"\x00\x01ogg", "audio/ogg")
    # multipart → только Authorization, без json Content-Type
    assert call["headers"] == {"Authorization": "Bearer sk-x"}


async def test_transcribe_audio_empty_text_when_missing():
    client = _Client({})
    assert await transcription.transcribe_audio(
        client, _provider(), b"x", "a.ogg", "audio/ogg"
    ) == ""
