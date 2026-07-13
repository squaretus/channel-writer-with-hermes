"""Тесты фонового ретрая упавших провайдеров.

Pure-логика отбора `llm_providers.due_for_retry` (провайдеры — SimpleNamespace, время заморожено NOW)
и один цикл-тест воркера `tasks.provider_retry.run_provider_retry` (моки на границе: list_providers +
check_provider, как Pattern B в test_llm_usage.py). Без сети/БД."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.llm_providers import due_for_retry

NOW = datetime(2026, 7, 7, 12, 0, tzinfo=timezone.utc)
INTERVAL = 600.0


def _p(**kw):
    base = dict(
        monitor_enabled=True, enabled=True, api_key="k", provider_type="openrouter",
        base_url="https://api", model="m", category="chat",
        status="error", cooldown_until=None, checked_at=None, position=0,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _due(providers):
    return due_for_retry(providers, NOW, INTERVAL)


def test_limited_cooldown_future_not_due():
    """limited с кулдауном в будущем → рано пробовать (ждём сброса лимита провайдера)"""
    p = _p(status="limited", cooldown_until=NOW + timedelta(seconds=30))
    assert _due([p]) == []


def test_limited_cooldown_passed_due():
    """limited, кулдаун прошёл → пора перепробовать"""
    p = _p(status="limited", cooldown_until=NOW - timedelta(seconds=1))
    assert _due([p]) == [p]


def test_error_checked_old_due():
    """error без тайминга, checked_at старше interval → пора (дефолтный интервал, 10 мин)"""
    p = _p(status="error", checked_at=NOW - timedelta(seconds=INTERVAL + 1))
    assert _due([p]) == [p]


def test_error_checked_recent_not_due():
    """error, недавно проверяли (моложе interval) → рано"""
    p = _p(status="error", checked_at=NOW - timedelta(seconds=10))
    assert _due([p]) == []


def test_error_never_checked_due():
    """error, ни разу не проверяли (checked_at=None) → пора"""
    assert _due([_p(status="error", checked_at=None)]) != []


def test_healthy_never_retried():
    """ok/unknown не трогаем — экономия квоты (пробуем только упавших)"""
    assert _due([_p(status="ok"), _p(status="unknown")]) == []


def test_skips_disabled_no_key_monitor_off_nonchat():
    """Пропускаем: monitor выключен / провайдер выключен / нет ключа / не-chat категория"""
    assert _due([_p(status="error", monitor_enabled=False)]) == []
    assert _due([_p(status="error", enabled=False)]) == []
    assert _due([_p(status="error", api_key="", provider_type="openrouter")]) == []
    assert _due([_p(status="error", category="embedding")]) == []


def test_no_key_type_without_key_is_due():
    """Ollama (ключ не нужен) с пустым ключом всё равно годен → пробуем"""
    assert _due([_p(status="error", api_key="", provider_type="ollama")]) != []


class _StopLoop(Exception):
    """Прерываем бесконечный цикл воркера после первой итерации (из мока asyncio.sleep)."""


async def test_worker_probes_only_due(monkeypatch):
    """Цикл воркера: check_provider вызывается РОВНО для «созревших» упавших, здоровых/свежих не трогает"""
    import pytest

    from app.tasks import provider_retry as pr

    due_p = _p(status="error", checked_at=None); due_p.id = "due"; due_p.label = "due"
    fresh_p = _p(status="error", checked_at=NOW - timedelta(seconds=5)); fresh_p.id = "fresh"; fresh_p.label = "fresh"
    healthy = _p(status="ok"); healthy.id = "ok"; healthy.label = "ok"

    class _FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

    class _FakeDT:
        @staticmethod
        def now(_tz=None):
            return NOW

    probed: list = []

    async def _list(_session):
        return [due_p, fresh_p, healthy]

    async def _check(pid):
        probed.append(pid)

    async def _sleep(_secs):
        raise _StopLoop

    monkeypatch.setattr(pr, "SessionLocal", lambda: _FakeSession())
    monkeypatch.setattr(pr, "datetime", _FakeDT)
    monkeypatch.setattr(pr.prov_svc, "list_providers", _list)
    monkeypatch.setattr(pr.quota_monitor, "check_provider", _check)
    monkeypatch.setattr(pr.asyncio, "sleep", _sleep)

    with pytest.raises(_StopLoop):
        await pr.run_provider_retry()
    assert probed == ["due"]
