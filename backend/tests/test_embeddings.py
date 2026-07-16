"""embeddings: батч-векторизация через OpenAI-совместимый /embeddings (граница httpx — фейк) +
выбор основного embedding-провайдера из quota-aware цепочки."""
import types

from app.services import embeddings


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

    async def post(self, url, json, headers, timeout):
        self.calls.append({"url": url, "json": json, "headers": headers})
        return _Resp(self._payload)


def _provider(extra_params=None):
    return types.SimpleNamespace(
        provider_type="openrouter", model="text-embedding-3-small",
        api_key="sk-x", base_url="https://openrouter.ai/api/v1",
        extra_params=extra_params or {},
    )


def test_build_embedding_body_merges_extra_params():
    """extra_params провайдера (напр. encoding_format='float' для строгого vLLM за LiteLLM) попадают
    в тело; model/input переопределить нельзя."""
    p = _provider({"encoding_format": "float", "model": "HACK", "input": "HACK"})
    body = embeddings.build_embedding_body(p, ["a", "b"])
    assert body["model"] == "text-embedding-3-small"
    assert body["input"] == ["a", "b"]
    assert body["encoding_format"] == "float"


def test_build_embedding_body_no_extra():
    body = embeddings.build_embedding_body(_provider(), "строка")
    assert body == {"model": "text-embedding-3-small", "input": "строка"}


async def test_embed_texts_returns_vectors_in_order():
    payload = {"data": [
        {"index": 1, "embedding": [0.4, 0.5]},
        {"index": 0, "embedding": [0.1, 0.2]},
    ]}
    client = _Client(payload)
    vecs = await embeddings.embed_texts(client, _provider(), ["a", "b"])
    assert vecs == [[0.1, 0.2], [0.4, 0.5]]
    assert client.calls[0]["url"].endswith("/embeddings")
    assert client.calls[0]["json"] == {"model": "text-embedding-3-small", "input": ["a", "b"]}


async def test_embed_texts_empty_input_no_call():
    client = _Client({"data": []})
    assert await embeddings.embed_texts(client, _provider(), []) == []
    assert client.calls == []


async def test_get_embedding_provider_picks_stable_primary(monkeypatch):
    """Стабильный основной по позиции (для embedding), а не quota-ротация."""
    prov = _provider()

    async def fake_list(_s):
        return [prov]

    monkeypatch.setattr(embeddings, "list_providers", fake_list)
    monkeypatch.setattr(embeddings, "primary_provider", lambda providers, category="chat": (
        prov if category == "embedding" else None
    ))
    assert await embeddings.get_embedding_provider(object()) is prov


async def test_get_embedding_provider_none_when_no_embedding(monkeypatch):
    async def fake_list(_s):
        return []

    monkeypatch.setattr(embeddings, "list_providers", fake_list)
    monkeypatch.setattr(embeddings, "primary_provider", lambda providers, category="chat": None)
    assert await embeddings.get_embedding_provider(object()) is None


def test_model_key_is_versioned_so_changing_embedded_text_forces_reindex():
    """Ключ indexed_by включает версию СОСТАВА текста, а не только провайдер+модель. Меняем состав
    (title-only → title+summary) — старые точки перестают считаться актуальными и переиндекс
    запускается сам, существующим механизмом бэклога."""
    provider = types.SimpleNamespace(provider_type="openrouter", model="bge-m3")
    key = embeddings.model_key(provider)
    assert key.startswith("openrouter:bge-m3")
    assert key != "openrouter:bge-m3"
