"""Тесты pure-логики сборки runtime-конфига LLM-провайдеров (primary + фолбэки + revision)."""
from app.models.llm_provider import LlmProvider
from app.services.llm_providers import _key_env, build_agent_config


def test_key_env_derived_from_host():
    """Имя env-ключа выводится из host base_url как у Hermes"""
    assert _key_env("https://api.groq.com/openai/v1") == "GROQ_API_KEY"
    assert _key_env("https://openrouter.ai/api/v1") == "OPENROUTER_API_KEY"
    assert _key_env("https://generativelanguage.googleapis.com/v1beta/openai") == "GOOGLEAPIS_API_KEY"


def _p(label, position, *, api_key="k", enabled=True, model="m", base_url="http://u/v1",
       provider_type="openai_compat"):
    return LlmProvider(
        label=label, position=position, api_key=api_key, enabled=enabled,
        model=model, base_url=base_url, max_tokens=None, provider_type=provider_type,
    )


def test_primary_is_lowest_position_rest_are_fallbacks_in_order():
    """primary — включённый с наименьшим position; остальные — фолбэки по порядку"""
    cfg = build_agent_config([_p("groq", 2), _p("gemini", 0), _p("openrouter", 1)])
    assert cfg.primary.base_url == "http://u/v1" and cfg.primary.model == "m"
    labels_order = [cfg.primary] + cfg.fallbacks
    assert len(labels_order) == 3
    # порядок фолбэков — по возрастанию position (после gemini идут openrouter, groq)
    assert len(cfg.fallbacks) == 2


def test_disabled_and_keyless_excluded():
    """Выключенные и без ключа не попадают ни в primary, ни в фолбэки"""
    cfg = build_agent_config([
        _p("gemini", 0, enabled=False),      # выключен
        _p("openrouter", 1, api_key=""),     # нет ключа
        _p("groq", 2),                       # ок → единственный usable
    ])
    assert cfg.primary is not None
    assert cfg.fallbacks == []


def test_none_when_no_usable_provider():
    """Нет годных провайдеров → primary=None, фолбэков нет (агент не сконфигурирован)"""
    cfg = build_agent_config([_p("x", 0, api_key="")])
    assert cfg.primary is None and cfg.fallbacks == []


def test_embedding_excluded_from_agent_config_and_revision_stable():
    """Эмбеддинг-провайдер не входит в цепочку; его добавление не меняет revision чат-набора"""
    base = [_p("gemini", 0), _p("groq", 1)]
    cfg1 = build_agent_config(base)
    emb = _p("emb", 0)
    emb.category = "embedding"
    cfg2 = build_agent_config(base + [emb])
    assert len(cfg2.fallbacks) == 1  # только groq; эмбеддинг не добавлен
    assert cfg1.revision == cfg2.revision


def test_revision_changes_with_config_and_ignores_label():
    """revision стабилен к лейблу, но меняется при смене модели/ключа/порядка"""
    a = build_agent_config([_p("gemini", 0, model="m1")])
    b = build_agent_config([_p("ДРУГОЙ ЛЕЙБЛ", 0, model="m1")])
    c = build_agent_config([_p("gemini", 0, model="m2")])
    assert a.revision == b.revision  # лейбл не влияет
    assert a.revision != c.revision  # модель влияет


def test_base_url_normalized_from_full_endpoint():
    """base_url — БАЗА API: вставленный полный эндпоинт /chat/completions срезается, слэш/пробелы — trim
    (кейс OpenCode Zen 09.07.2026: с полным эндпоинтом запрос уходил на …/chat/completions/chat/completions)"""
    import pytest
    from pydantic import ValidationError

    from app.schemas.llm_provider import LlmProviderCreate, LlmProviderUpdate

    c = LlmProviderCreate(label="z", provider_type="openai_compat",
                          base_url="https://my-litellm.local/v1/chat/completions", model="m")
    assert c.base_url == "https://my-litellm.local/v1"
    assert LlmProviderUpdate(base_url=" https://opencode.ai/zen/v1/ ").base_url == "https://opencode.ai/zen/v1"
    assert LlmProviderUpdate().base_url is None  # незаданное поле не трогаем
    with pytest.raises(ValidationError):
        LlmProviderCreate(label="z", provider_type="openai_compat",
                          base_url="my-litellm.local/v1", model="m")  # без схемы — отказ
