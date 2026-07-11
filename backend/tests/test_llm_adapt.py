"""Тесты адаптации запроса под ТИП провайдера (по докам): strip reasoning + правильная форма
reasoning + output-cap ключом token_param типа + мердж extra_params (generic)."""
from app.services.llm_adapt import adapt_request, provider_kind, strip_reasoning
from app.services.provider_types import infer_type

GROQ = "https://api.groq.com/openai/v1"
OR = "https://openrouter.ai/api/v1"
GEM = "https://generativelanguage.googleapis.com/v1beta/openai"


def test_provider_kind():
    """Эвристика по host жива (legacy/backfill), продовые пути ходят по provider_type"""
    assert provider_kind(GROQ) == "groq"
    assert provider_kind(OR) == "openrouter"
    assert provider_kind(GEM) == "gemini"
    assert provider_kind("https://api.example.com/v1") == "generic"


def test_infer_type_for_backfill():
    """infer_type различает все 8 типов по base_url (эвристика backfill миграции 0015);
    ollama.com → облако РАНЬШЕ локального ollama (оба содержат «ollama»)"""
    assert infer_type(GROQ) == "groq"
    assert infer_type(OR) == "openrouter"
    assert infer_type(GEM) == "gemini"
    assert infer_type("https://opencode.ai/zen/v1") == "opencode"
    assert infer_type("https://ollama.com/v1") == "ollama_cloud"
    assert infer_type("http://host.docker.internal:11434/v1") == "ollama"
    assert infer_type("https://api.kilo.ai/api/gateway") == "kilocode"
    assert infer_type("https://my-litellm.local/v1") == "openai_compat"


def test_new_gateways_reasoning_and_token_cap():
    """Ollama Cloud: reasoning_effort top-level (generic) + max_tokens; KiloCode: off → ничего,
    но token-cap max_tokens тоже пробрасывается"""
    oc = adapt_request({"messages": [], "max_tokens": 500}, model="gpt-oss:120b",
                       max_tokens=None, provider_type="ollama_cloud", reasoning_effort="high")
    assert oc["reasoning_effort"] == "high" and oc["max_tokens"] == 500
    kc = adapt_request({"messages": [], "max_tokens": 800}, model="anthropic/claude-sonnet-4.5",
                       max_tokens=None, provider_type="kilocode", reasoning_effort="off")
    assert "reasoning_effort" not in kc and "reasoning" not in kc and kc["max_tokens"] == 800


def test_strip_reasoning_removes_hermes_keys():
    body = {"reasoning_effort": "medium", "think": True, "reasoning": {"effort": "high"},
            "extra_body": {"google": {"thinking_config": {}}, "keep": 1}, "messages": []}
    strip_reasoning(body)
    assert "reasoning_effort" not in body and "think" not in body and "reasoning" not in body
    assert body["extra_body"] == {"keep": 1}  # google снят, остальное цело
    assert body["messages"] == []


def test_off_omits_for_groq_and_openrouter():
    """off (не-reasoning модель) → у Groq/OpenRouter НЕ шлём reasoning вообще"""
    g = adapt_request({"think": True, "messages": []}, model="llama-4-scout",
                      max_tokens=None, provider_type="groq", reasoning_effort="off")
    assert "reasoning_effort" not in g and "reasoning" not in g and "think" not in g
    o = adapt_request({"reasoning_effort": "medium"}, model="qwen/qwen3-next-80b-a3b-instruct:free",
                      max_tokens=None, provider_type="openrouter", reasoning_effort="off")
    assert "reasoning" not in o and "reasoning_effort" not in o


def test_off_disables_thinking_on_gemini():
    """Gemini думает по умолчанию → off/none гасят через reasoning_effort:none"""
    g = adapt_request({}, model="gemini-2.5-flash", max_tokens=None,
                      provider_type="gemini", reasoning_effort="off")
    assert g["reasoning_effort"] == "none"


def test_openrouter_uses_reasoning_object():
    o = adapt_request({}, model="x", max_tokens=None, provider_type="openrouter", reasoning_effort="medium")
    assert o["reasoning"] == {"effort": "medium"} and "reasoning_effort" not in o


def test_groq_reasoning_effort_and_format_with_tools():
    g = adapt_request({"tools": [{"type": "function"}]}, model="qwen/qwen3.6-27b",
                      max_tokens=None, provider_type="groq", reasoning_effort="default")
    assert g["reasoning_effort"] == "default"
    assert g["reasoning_format"] == "hidden"


def test_groq_gpt_oss_no_reasoning_format():
    g = adapt_request({"tools": [{"type": "function"}]}, model="openai/gpt-oss-120b",
                      max_tokens=None, provider_type="groq", reasoning_effort="high")
    assert g["reasoning_effort"] == "high" and "reasoning_format" not in g


def test_generic_types_use_top_level_reasoning_effort():
    """opencode/ollama/openai_compat — generic-форма: top-level reasoning_effort, off → не слать"""
    for t in ("opencode", "ollama", "openai_compat"):
        b = adapt_request({}, model="m", max_tokens=None, provider_type=t, reasoning_effort="low")
        assert b["reasoning_effort"] == "low", t
        off = adapt_request({}, model="m", max_tokens=None, provider_type=t, reasoning_effort="off")
        assert "reasoning_effort" not in off, t


def test_model_and_max_tokens_cap():
    """Кап действует; у generic-типов остаётся max_tokens; не задираем выше запрошенного"""
    b = adapt_request({"max_tokens": 30000}, model="m", max_tokens=2048,
                      provider_type="openai_compat", reasoning_effort="off")
    assert b["model"] == "m" and b["max_tokens"] == 2048
    b2 = adapt_request({"max_tokens": 500}, model="m", max_tokens=2048,
                       provider_type="ollama", reasoning_effort="off")
    assert b2["max_tokens"] == 500  # не задираем выше запрошенного


def test_opencode_and_groq_rename_to_max_completion_tokens():
    """OpenCode reasoning-модели ПАДАЮТ на max_tokens (нужен max_completion_tokens,
    anomalyco/opencode#5421), у Groq он deprecated → входящий max_tokens ВСЕГДА переименовывается,
    даже без серверного капа"""
    for t in ("opencode", "groq"):
        b = adapt_request({"max_tokens": 900}, model="m", max_tokens=None,
                          provider_type=t, reasoning_effort="off")
        assert "max_tokens" not in b, t
        assert b["max_completion_tokens"] == 900, t
    capped = adapt_request({"max_tokens": 30000}, model="m", max_tokens=2048,
                           provider_type="groq", reasoning_effort="off")
    assert capped["max_completion_tokens"] == 2048 and "max_tokens" not in capped


def test_extra_params_merge_skips_protected_keys():
    """extra_params (openai_compat) мерджатся в тело, но служебные ключи молча пропускаются —
    защита в глубину поверх валидации схем"""
    b = adapt_request(
        {"messages": [{"role": "user", "content": "hi"}], "stream": True},
        model="m", max_tokens=None, provider_type="openai_compat", reasoning_effort="off",
        extra_params={"temperature": 0.6, "top_p": 0.9, "model": "ХАКНУТО", "stream": False},
    )
    assert b["temperature"] == 0.6 and b["top_p"] == 0.9
    assert b["model"] == "m" and b["stream"] is True  # служебные не перетёрты
    без = adapt_request({}, model="m", max_tokens=None,
                        provider_type="openai_compat", reasoning_effort="off", extra_params=None)
    assert "temperature" not in без
