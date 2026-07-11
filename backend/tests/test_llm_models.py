"""Листинг чат-моделей per-type (services/llm_models.list_models) + роут «модели по типу»
(POST /admin/llm-provider-types/{type}/models — автозагрузка в форме добавления, ДО сохранения).

Граница httpx — фейковый клиент, записывающий запрос (стиль test_provider_test.py).
"""
import pytest
from fastapi import HTTPException

from app.services.llm_models import list_models


class _FakeResp:
    def __init__(self, json_data):
        self._json = json_data

    def json(self):
        return self._json


class _FakeClient:
    def __init__(self, json_data):
        self._json = json_data
        self.calls = []

    async def get(self, url, params=None, headers=None):
        self.calls.append({"url": url, "params": params, "headers": headers or {}})
        return _FakeResp(self._json)


async def test_ollama_lists_without_authorization():
    """Ollama: generic /models БЕЗ Authorization (ключа нет), модели free"""
    client = _FakeClient({"data": [{"id": "qwen3:8b"}, {"id": "nomic-embed-text"}]})
    out = await list_models(client, kind="ollama",
                            base_url="http://host.docker.internal:11434/v1", api_key="")
    assert out == [{"id": "qwen3:8b", "free": True}]  # embed отсеян фильтром не-чата
    assert "Authorization" not in client.calls[0]["headers"]
    assert client.calls[0]["url"].endswith("/v1/models")


async def test_opencode_lists_with_bearer():
    """OpenCode/generic: /models с Bearer-ключом"""
    client = _FakeClient({"data": [{"id": "deepseek-v4-flash-free"}]})
    out = await list_models(client, kind="opencode", base_url="https://opencode.ai/zen/v1", api_key="k")
    assert out == [{"id": "deepseek-v4-flash-free", "free": True}]
    assert client.calls[0]["headers"]["Authorization"] == "Bearer k"


async def test_openrouter_filters_still_apply():
    """OpenRouter: истёкшие/без tools/не-текстовые отсеяны; free по :free или нулевой цене"""
    client = _FakeClient({"data": [
        {"id": "a:free", "supported_parameters": ["tools"],
         "architecture": {"output_modalities": ["text"]}},
        {"id": "b", "supported_parameters": [],
         "architecture": {"output_modalities": ["text"]}},          # без tools
        {"id": "c", "supported_parameters": ["tools"], "expiration_date": "2026-01-01",
         "architecture": {"output_modalities": ["text"]}},          # истёкшая
        {"id": "d", "supported_parameters": ["tools"],
         "architecture": {"output_modalities": ["text"]},
         "pricing": {"prompt": "0.01", "completion": "0.02"}},      # платная
    ]})
    out = await list_models(client, kind="openrouter", base_url="https://openrouter.ai/api/v1", api_key="k")
    assert out == [{"id": "a:free", "free": True}, {"id": "d", "free": False}]


async def test_ollama_cloud_free_from_manual_list():
    """Ollama Cloud: /v1/models с Bearer; API признака free/paid не даёт → free по ручному списку
    (_OLLAMA_CLOUD_FREE), остальные платные"""
    client = _FakeClient({"data": [
        {"id": "gpt-oss:120b"},      # в списке → free
        {"id": "deepseek-v3.1:671b"},  # не в списке → paid
        {"id": "nomic-embed-text"},  # не чат → отсеян
    ]})
    out = await list_models(client, kind="ollama_cloud", base_url="https://ollama.com/v1", api_key="k")
    assert out == [
        {"id": "gpt-oss:120b", "free": True},
        {"id": "deepseek-v3.1:671b", "free": False},
    ]
    assert client.calls[0]["headers"]["Authorization"] == "Bearer k"
    assert client.calls[0]["url"] == "https://ollama.com/v1/models"


async def test_kilocode_free_flag_from_pricing_and_suffix():
    """KiloCode: :free-суффикс или нулевая цена → free; платная модель → free=False"""
    client = _FakeClient({"data": [
        {"id": "stepfun/step-3.7-flash:free", "pricing": {"prompt": "0.01", "completion": "0.02"}},
        {"id": "poolside/laguna-m.1", "pricing": {"prompt": "0", "completion": "0"}},
        {"id": "anthropic/claude-sonnet-4.5", "pricing": {"prompt": "3", "completion": "15"}},
    ]})
    out = await list_models(client, kind="kilocode",
                            base_url="https://api.kilo.ai/api/gateway", api_key="k")
    assert out == [
        {"id": "stepfun/step-3.7-flash:free", "free": True},   # по суффиксу, несмотря на цену
        {"id": "poolside/laguna-m.1", "free": True},           # по нулевой цене
        {"id": "anthropic/claude-sonnet-4.5", "free": False},  # платная
    ]
    assert client.calls[0]["url"] == "https://api.kilo.ai/api/gateway/models"


async def test_embedding_listing_gemini_and_generic():
    """category=embedding: gemini берёт embedContent (generateContent отсеян), generic — по allowlist"""
    gclient = _FakeClient({"models": [
        {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
    ]})
    out = await list_models(
        gclient, kind="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai", api_key="g",
        category="embedding",
    )
    assert out == [{"id": "text-embedding-004", "free": True}]

    client = _FakeClient({"data": [{"id": "nomic-embed-text"}, {"id": "bge-m3"}, {"id": "llama-4-scout"}]})
    out2 = await list_models(client, kind="ollama", base_url="http://u/v1", api_key="", category="embedding")
    assert out2 == [{"id": "nomic-embed-text", "free": True}, {"id": "bge-m3", "free": True}]  # чат отсеян


async def test_embedding_openrouter_uses_modality_endpoint():
    """OpenRouter эмбеддинги: запрос идёт с ?output_modalities=embeddings; эндпоинт авторитетен →
    берём ВСЕ (включая id без embed-подстроки, напр. sentence-transformers/all-minilm), free по pricing"""
    client = _FakeClient({"data": [
        {"id": "openai/text-embedding-3-large", "pricing": {"prompt": "0.13", "completion": "0"}},
        {"id": "sentence-transformers/all-minilm-l12-v2", "pricing": {"prompt": "0", "completion": "0"}},
        {"id": "nvidia/llama-nemotron-embed-vl-1b-v2:free", "pricing": {"prompt": "0.5"}},
    ]})
    out = await list_models(client, kind="openrouter", base_url="https://openrouter.ai/api/v1",
                            api_key="k", category="embedding")
    assert client.calls[0]["params"] == {"output_modalities": "embeddings"}
    assert out == [
        {"id": "openai/text-embedding-3-large", "free": False},
        {"id": "sentence-transformers/all-minilm-l12-v2", "free": True},   # без substring — взят эндпоинтом
        {"id": "nvidia/llama-nemotron-embed-vl-1b-v2:free", "free": True}, # :free суффикс
    ]


async def test_speech_listing_groq_and_gemini_guard():
    """category=speech: generic-тип (groq) отдаёт только whisper/transcribe-модели (чат отсеян, free=True);
    gemini не speech-провайдер → []"""
    client = _FakeClient({"data": [
        {"id": "whisper-large-v3"},
        {"id": "whisper-large-v3-turbo"},
        {"id": "distil-whisper-large-v3-en"},
        {"id": "llama-4-scout"},  # чат — отсеян
    ]})
    out = await list_models(client, kind="groq", base_url="https://api.groq.com/openai/v1",
                            api_key="k", category="speech")
    assert out == [
        {"id": "whisper-large-v3", "free": True},
        {"id": "whisper-large-v3-turbo", "free": True},
        {"id": "distil-whisper-large-v3-en", "free": True},
    ]

    gclient = _FakeClient({"models": [
        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
    ]})
    out2 = await list_models(gclient, kind="gemini",
                             base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                             api_key="g", category="speech")
    assert out2 == []  # gemini не speech-провайдер


async def test_gemini_native_endpoint_and_filter():
    """Gemini: нативный v1beta/models (срез /openai) с x-goog-api-key и фильтром generateContent"""
    client = _FakeClient({"models": [
        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/embedding-001", "supportedGenerationMethods": ["embedContent"]},
    ]})
    out = await list_models(
        client, kind="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai", api_key="g",
    )
    assert out == [{"id": "gemini-2.5-flash", "free": True}]
    call = client.calls[0]
    assert call["url"] == "https://generativelanguage.googleapis.com/v1beta/models"
    assert call["headers"]["x-goog-api-key"] == "g"


# --- роут POST /admin/llm-provider-types/{type}/models ---


async def test_models_by_type_unknown_type_404():
    from app.api.v1.admin_llm import models_by_type
    from app.schemas.llm_provider import ModelsByTypeIn

    with pytest.raises(HTTPException) as e:
        await models_by_type("нет-такого", ModelsByTypeIn())
    assert e.value.status_code == 404


async def test_models_by_type_key_gate_per_type(monkeypatch):
    """groq без ключа → «нет ключа» (без сети); ollama без ключа → модели (гейт по needs_key)"""
    from app.api.v1 import admin_llm
    from app.schemas.llm_provider import ModelsByTypeIn

    async def fake_list_models(_client, *, kind, base_url, api_key, category="chat"):
        return [{"id": "qwen3:8b", "free": True}]

    monkeypatch.setattr(admin_llm, "list_models", fake_list_models)

    groq = await admin_llm.models_by_type("groq", ModelsByTypeIn())
    assert groq == {"models": [], "error": "нет ключа"}

    ollama = await admin_llm.models_by_type("ollama", ModelsByTypeIn())
    assert ollama == {"models": [{"id": "qwen3:8b", "free": True}]}


async def test_models_by_type_passes_category(monkeypatch):
    """models_by_type прокидывает category в list_models (эмбеддинг-вкладка формы добавления)"""
    from app.api.v1 import admin_llm
    from app.schemas.llm_provider import ModelsByTypeIn

    seen: dict = {}

    async def fake_list(_c, *, kind, base_url, api_key, category="chat"):
        seen["category"] = category
        return []

    monkeypatch.setattr(admin_llm, "list_models", fake_list)
    await admin_llm.models_by_type("ollama", ModelsByTypeIn(category="embedding"))
    assert seen["category"] == "embedding"


async def test_models_by_type_openai_compat_requires_base_url():
    """openai_compat без base_url → 422 (resolve_base_url)"""
    from app.api.v1.admin_llm import models_by_type
    from app.schemas.llm_provider import ModelsByTypeIn

    with pytest.raises(HTTPException) as e:
        await models_by_type("openai_compat", ModelsByTypeIn(api_key="k"))
    assert e.value.status_code == 422
