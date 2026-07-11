"""Роли провайдеров для UI (primary/fallback/no_key/disabled) — из ТОЙ ЖЕ логики, что реальный
роутинг llm-прокси (ordered_candidates): quota-aware, провайдер в кулдауне primary не считается."""
import uuid
from datetime import datetime, timedelta, timezone

from app.models.llm_provider import LlmProvider
from app.services.llm_providers import ordered_candidates, provider_roles

NOW = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)


def _p(label, position, *, api_key="k", enabled=True, status="ok", cooldown=None,
       provider_type="openai_compat"):
    p = LlmProvider(
        label=label, position=position, api_key=api_key, enabled=enabled,
        model="m", base_url="http://u/v1", max_tokens=None, provider_type=provider_type,
        status=status, cooldown_until=cooldown,
    )
    p.id = uuid.uuid4()
    return p


def test_keyless_ollama_is_usable_but_keyless_generic_is_not():
    """Ollama без ключа — полноценный кандидат цепочки (ключ типу не нужен);
    openai_compat без ключа — по-прежнему no_key"""
    ollama = _p("ollama", 0, api_key="", provider_type="ollama")
    generic = _p("litellm", 1, api_key="", provider_type="openai_compat")
    roles = provider_roles([ollama, generic], NOW)
    assert roles[ollama.id] == ("primary", None)
    assert roles[generic.id] == ("no_key", None)
    assert [p.label for p in ordered_candidates([ollama, generic], NOW)] == ["ollama"]


def test_primary_is_first_by_position_when_all_available():
    a, b = _p("a", 0), _p("b", 1)
    roles = provider_roles([a, b], NOW)
    assert roles[a.id] == ("primary", None)
    assert roles[b.id] == ("fallback", 1)


def test_roles_are_independent_per_category():
    """У каждой категории СВОЯ цепочка основной→фолбэки. Эмбеддинг-провайдер — primary СВОЕЙ вкладки,
    но в чат-цепочку (ordered_candidates по умолчанию) не попадает; речь — отдельная категория."""
    chat = _p("chat", 0)
    emb0, emb1 = _p("emb0", 0), _p("emb1", 1)
    emb0.category = emb1.category = "embedding"
    speech = _p("speech", 0)
    speech.category = "speech"
    roles = provider_roles([chat, emb0, emb1, speech], NOW)
    assert roles[chat.id] == ("primary", None)      # primary своей (chat) категории
    assert roles[emb0.id] == ("primary", None)      # primary своей (embedding) категории
    assert roles[emb1.id] == ("fallback", 1)        # фолбэк внутри embedding
    assert roles[speech.id] == ("primary", None)    # primary своей (speech) категории
    # чат-цепочка (default) не тянет чужие категории
    assert [p.label for p in ordered_candidates([chat, emb0, emb1, speech], NOW)] == ["chat"]
    # у каждой категории свой ordered_candidates
    assert [p.label for p in ordered_candidates([chat, emb0, emb1], NOW, category="embedding")] == [
        "emb0", "emb1"
    ]


def test_cooldown_provider_loses_primary():
    """Провайдер №1 в активном кулдауне → primary уезжает к следующему (раньше фронт врал:
    считал primary «первым включённым с ключом» без учёта квоты)"""
    a = _p("a", 0, cooldown=NOW + timedelta(minutes=5))
    b = _p("b", 1)
    roles = provider_roles([a, b], NOW)
    assert roles[b.id] == ("primary", None)
    assert roles[a.id] == ("fallback", 1)  # в хвосте цепочки, но прокси его ещё попробует


def test_error_provider_goes_to_tail():
    a, b = _p("a", 0, status="error"), _p("b", 1)
    assert [p.id for p in ordered_candidates([a, b], NOW)] == [b.id, a.id]


def test_expired_cooldown_restores_primary():
    a = _p("a", 0, cooldown=NOW - timedelta(minutes=1))
    b = _p("b", 1)
    assert provider_roles([a, b], NOW)[a.id] == ("primary", None)


def test_disabled_and_no_key_roles():
    off = _p("off", 0, enabled=False)
    keyless = _p("keyless", 1, api_key="")
    ok = _p("ok", 2)
    roles = provider_roles([off, keyless, ok], NOW)
    assert roles[off.id] == ("disabled", None)
    assert roles[keyless.id] == ("no_key", None)
    assert roles[ok.id] == ("primary", None)


def test_roles_consistent_with_ordered_candidates():
    """Инвариант: primary в ролях == первый в фактическом порядке проб прокси"""
    ps = [_p("a", 0, status="error"), _p("b", 1, cooldown=NOW + timedelta(hours=1)), _p("c", 2)]
    chain = ordered_candidates(ps, NOW)
    roles = provider_roles(ps, NOW)
    assert roles[chain[0].id] == ("primary", None)
    assert all(roles[p.id] == ("fallback", i) for i, p in enumerate(chain) if i > 0)
