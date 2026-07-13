"""Фоновый ретрай упавших LLM-провайдеров: раз в тик ищет провайдеров в статусе error/limited,
у которых подошло время повторной пробы (по timing-данным провайдера — cooldown_until; без данных —
раз в settings.provider_retry_interval), и делает лёгкую пробу (quota_monitor.check_provider).

Восстановился → status=ok, кулдаун снят → СЛЕДУЮЩИЙ запрос снова берёт его как primary по его position
(порядок не меняется). Стартует в lifespan backend рядом с archiver/rss-poller (через Supervisor)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from ..config import settings
from ..database import SessionLocal
from ..services import llm_providers as prov_svc
from ..services import quota_monitor


async def run_provider_retry() -> None:
    """Бесконечный цикл: перепроверяет «созревших» упавших провайдеров лёгкой пробой."""
    while True:
        try:
            if settings.provider_retry_enabled:
                async with SessionLocal() as session:
                    providers = await prov_svc.list_providers(session)
                now = datetime.now(timezone.utc)
                due = prov_svc.due_for_retry(providers, now, settings.provider_retry_interval)
                for p in due:
                    try:
                        await quota_monitor.check_provider(p.id)
                    except Exception as e:  # noqa: BLE001 — проба best-effort, цикл не роняем
                        print(f"[provider-retry] {getattr(p, 'label', p.id)}: ошибка пробы {e}")
                if due:
                    print(f"[provider-retry] перепроверено упавших провайдеров: {len(due)}")
        except Exception as e:  # noqa: BLE001
            print(f"[provider-retry] цикл: ошибка {e}")
        await asyncio.sleep(settings.provider_retry_tick)
