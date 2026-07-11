"""Реестр типов провайдеров (provider_types) + валидация схем Create/Update по типу.

Причина (09.07.2026): свободный ввод base_url приводил к ошибкам (полный эндпоинт в base_url,
max_tokens у OpenCode). Теперь тип выбирается из реестра: base_url фиксирован/дефолтен,
параметры заведомо известны.
"""
import pytest
from pydantic import ValidationError

from app.schemas.llm_provider import LlmProviderCreate, LlmProviderUpdate
from app.services.provider_types import (
    PROTECTED_BODY_KEYS,
    REGISTRY,
    auth_headers,
    needs_key,
    resolve_base_url,
    token_param,
)


def test_registry_invariants():
    """8 типов; fixed у облачных, editable у ollama/openai_compat; ключ не нужен только локальному
    Ollama; max_completion_tokens у groq/opencode"""
    assert list(REGISTRY) == [
        "gemini", "openrouter", "groq", "opencode", "ollama", "ollama_cloud", "kilocode", "openai_compat"
    ]
    for tid in ("gemini", "openrouter", "groq", "opencode"):
        t = REGISTRY[tid]
        assert not t.base_url_editable and t.base_url and t.needs_key, tid
    assert REGISTRY["ollama"].base_url_editable and not needs_key("ollama")
    assert REGISTRY["openai_compat"].base_url_editable and REGISTRY["openai_compat"].base_url is None
    assert token_param("groq") == token_param("opencode") == "max_completion_tokens"
    assert token_param("gemini") == token_param("ollama") == "max_tokens"
    assert REGISTRY["openai_compat"].supports_extra_params
    assert not any(REGISTRY[t].supports_extra_params for t in REGISTRY if t != "openai_compat")


def test_registry_titles_and_categories():
    """Ollama Local / OpenAI-совместимый (без приписки); способности типов по категориям (вкладкам):
    chat — у всех, embedding — openrouter/gemini/ollama/openai_compat, speech — groq/openai_compat"""
    assert REGISTRY["ollama"].title == "Ollama Local"
    assert REGISTRY["openai_compat"].title == "OpenAI-совместимый"
    assert all("chat" in REGISTRY[t].categories for t in REGISTRY)
    embedding = {t for t in REGISTRY if "embedding" in REGISTRY[t].categories}
    assert embedding == {"gemini", "openrouter", "ollama", "openai_compat"}
    speech = {t for t in REGISTRY if "speech" in REGISTRY[t].categories}
    assert speech == {"groq", "openai_compat"}
    assert "embedding" not in REGISTRY["opencode"].categories
    assert "speech" not in REGISTRY["gemini"].categories


def test_new_cloud_gateways_registry():
    """ollama_cloud/kilocode — fixed base_url, ключ обязателен, max_tokens, без extra_params"""
    oc = REGISTRY["ollama_cloud"]
    assert oc.base_url == "https://ollama.com/v1" and not oc.base_url_editable
    assert oc.needs_key and token_param("ollama_cloud") == "max_tokens" and not oc.supports_extra_params
    kc = REGISTRY["kilocode"]
    assert kc.base_url == "https://api.kilo.ai/api/gateway" and not kc.base_url_editable
    assert kc.needs_key and token_param("kilocode") == "max_tokens" and not kc.supports_extra_params


def test_create_new_gateways_use_fixed_base_url():
    """Create ollama_cloud/kilocode — клиентский base_url игнорируется, ставится реестровый"""
    oc = LlmProviderCreate(label="OC", provider_type="ollama_cloud",
                           base_url="https://evil.example/v1", model="gpt-oss:120b", api_key="k")
    assert oc.base_url == "https://ollama.com/v1"
    kc = LlmProviderCreate(label="KC", provider_type="kilocode",
                           base_url="https://evil.example", model="anthropic/claude-sonnet-4.5", api_key="k")
    assert kc.base_url == "https://api.kilo.ai/api/gateway"


def test_resolve_base_url_rules():
    """fixed-тип игнорирует клиентское значение; ollama берёт дефолт; openai_compat без url — ошибка"""
    assert resolve_base_url("groq", "https://evil.example/v1") == "https://api.groq.com/openai/v1"
    assert resolve_base_url("ollama", None) == "http://host.docker.internal:11434/v1"
    assert resolve_base_url("ollama", "http://192.168.1.5:11434/v1") == "http://192.168.1.5:11434/v1"
    with pytest.raises(ValueError):
        resolve_base_url("openai_compat", None)
    with pytest.raises(ValueError):
        resolve_base_url("нет-такого", "http://u/v1")


def test_auth_headers_only_with_key():
    """Bearer только при непустом ключе (Ollama ходит без Authorization)"""
    assert auth_headers("k") == {"Authorization": "Bearer k"}
    assert auth_headers("") == {} and auth_headers(None) == {}


def test_create_fixed_type_ignores_client_base_url():
    """У fixed-типа base_url клиента игнорируется — ставится реестровый"""
    c = LlmProviderCreate(label="G", provider_type="groq",
                          base_url="https://evil.example/v1", model="m")
    assert c.base_url == "https://api.groq.com/openai/v1"


def test_create_ollama_defaults_and_openai_compat_requires_url():
    """ollama без base_url получает докер-дефолт; openai_compat без base_url → ValidationError"""
    o = LlmProviderCreate(label="O", provider_type="ollama", model="qwen3")
    assert o.base_url == "http://host.docker.internal:11434/v1"
    with pytest.raises(ValidationError):
        LlmProviderCreate(label="L", provider_type="openai_compat", model="m")


def test_extra_params_validation():
    """Служебные ключи/не-объект/чужой тип → ошибка; валидные доп-параметры проходят"""
    ok = LlmProviderCreate(label="L", provider_type="openai_compat", base_url="http://u/v1",
                           model="m", extra_params={"temperature": 0.6})
    assert ok.extra_params == {"temperature": 0.6}
    for bad_key in sorted(PROTECTED_BODY_KEYS):
        with pytest.raises(ValidationError):
            LlmProviderCreate(label="L", provider_type="openai_compat", base_url="http://u/v1",
                              model="m", extra_params={bad_key: 1})
    with pytest.raises(ValidationError):
        LlmProviderCreate(label="L", provider_type="openai_compat", base_url="http://u/v1",
                          model="m", extra_params="не dict")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):  # extra_params у типа без поддержки
        LlmProviderCreate(label="G", provider_type="groq", model="m",
                          extra_params={"temperature": 0.6})
    with pytest.raises(ValidationError):  # и в Update тоже валидируются
        LlmProviderUpdate(extra_params={"stream": False})


def test_update_has_no_provider_type():
    """provider_type immutable: в Update поля нет, лишнее значение молча отбрасывается"""
    assert "provider_type" not in LlmProviderUpdate.model_fields
    upd = LlmProviderUpdate(provider_type="groq")
    assert upd.model_dump(exclude_unset=True) == {}


async def test_service_update_rejects_fixed_base_url_and_alien_extra_params():
    """Сервис: смена base_url у fixed-типа и extra_params у не-generic → ValueError (роут → 422)"""
    import types

    from app.services import llm_providers as svc

    p = types.SimpleNamespace(provider_type="groq", model="m", enabled=True, category="chat")

    class _S:
        async def get(self, _m, _pid):
            return p

        async def commit(self):
            return None

        async def refresh(self, _o):
            return None

    with pytest.raises(ValueError):
        await svc.update_provider(_S(), "id", LlmProviderUpdate(base_url="http://u/v1"))
    with pytest.raises(ValueError):
        await svc.update_provider(_S(), "id", LlmProviderUpdate(extra_params={"temperature": 1}))
    # label у fixed-типа менять можно
    out = await svc.update_provider(_S(), "id", LlmProviderUpdate(label="новый"))
    assert out.label == "новый"
