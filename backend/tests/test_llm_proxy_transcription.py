"""proxy_transcription: STT-прокси форвардит аудио speech-цепочке с failover; тело провайдера
отдаётся как есть; пустая цепочка → 503. Границы (httpx-клиент, quota/usage-запись в БД) — фейки."""
import types

from app.services import llm_proxy


class _Resp:
    def __init__(self, status_code, content=b"", content_type="application/json"):
        self.status_code = status_code
        self.content = content
        self.headers = {"content-type": content_type}


class _Client:
    def __init__(self, responses):
        self._responses = list(responses)  # по одному на кандидата, по порядку
        self.calls = []

    async def post(self, url, files, data, headers):
        self.calls.append({"url": url, "files": files, "data": data, "headers": headers})
        r = self._responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _provider(label, model="whisper-large-v3", ptype="groq"):
    return types.SimpleNamespace(
        id=f"id-{label}", label=label, model=model, provider_type=ptype,
        base_url="https://api.groq.com/openai/v1", api_key="sk-x", extra_params={},
    )


def _patch(monkeypatch, candidates, client):
    async def fake_ordered(category="chat"):
        assert category == "speech"
        return candidates

    async def noop_status(*a, **k):
        return None

    usages = []

    async def fake_usage(**kw):
        usages.append(kw)

    monkeypatch.setattr(llm_proxy, "_ordered_candidates", fake_ordered)
    monkeypatch.setattr(llm_proxy, "_update_status", noop_status)
    monkeypatch.setattr(llm_proxy, "record_usage", fake_usage)
    monkeypatch.setattr(llm_proxy, "_client", client)
    return usages


async def test_empty_speech_chain_returns_503(monkeypatch):
    _patch(monkeypatch, [], _Client([]))
    resp = await llm_proxy.proxy_transcription(b"ogg", "voice.ogg", "audio/ogg")
    assert resp.status_code == 503


async def test_success_passes_provider_body_and_records_usage(monkeypatch):
    prov = _provider("Groq")
    client = _Client([_Resp(200, content=b'{"text": "\\u043f\\u0440\\u0438\\u0432\\u0435\\u0442"}')])
    usages = _patch(monkeypatch, [prov], client)
    resp = await llm_proxy.proxy_transcription(b"ogg", "voice.ogg", "audio/ogg")
    assert resp.status_code == 200
    assert resp.body == b'{"text": "\\u043f\\u0440\\u0438\\u0432\\u0435\\u0442"}'
    call = client.calls[0]
    assert call["url"].endswith("/audio/transcriptions")
    assert call["data"] == {"model": "whisper-large-v3"}
    assert call["files"]["file"] == ("voice.ogg", b"ogg", "audio/ogg")
    assert call["headers"] == {"Authorization": "Bearer sk-x"}
    assert usages and usages[0]["source"] == "proxy" and usages[0]["status_code"] == 200


async def test_failover_to_second_on_first_error(monkeypatch):
    bad, good = _provider("Groq"), _provider("OpenAI-совм", ptype="openai_compat")
    client = _Client([_Resp(500, content=b"boom"), _Resp(200, content=b'{"text": "ok"}')])
    # openai_compat проходит SSRF-guard — замокать в no-op
    async def ok_guard(_url):
        return None

    monkeypatch.setattr(llm_proxy, "assert_public_url_async", ok_guard)
    usages = _patch(monkeypatch, [bad, good], client)
    resp = await llm_proxy.proxy_transcription(b"ogg", "voice.ogg", "audio/ogg")
    assert resp.status_code == 200
    assert resp.body == b'{"text": "ok"}'
    assert len(client.calls) == 2
    # оба обращения учтены (ошибка первого + успех второго)
    assert [u["status_code"] for u in usages] == [500, 200]


async def test_all_fail_returns_502(monkeypatch):
    client = _Client([_Resp(500, content=b"boom")])
    _patch(monkeypatch, [_provider("Groq")], client)
    resp = await llm_proxy.proxy_transcription(b"ogg", "voice.ogg", "audio/ogg")
    assert resp.status_code == 502
