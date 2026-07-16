"""Конфигурация backend из переменных окружения (pydantic-settings)."""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://tgchan:tgchan@localhost:5432/tgchan"

    bundle_dir: str = "../parse_tg"
    account_id: str = ""
    account_label: str = ""
    use_proxy: bool = False
    proxy_type: str = "socks5"

    bundles_dir: str = "../bundles"

    listener_wait_time: float = 1.0
    reconcile_interval: float = 10.0
    reconnect_retry_interval: float = 1800.0  # авто-ретрай упавшей TG-сессии (listener), 30 мин
    media_dir: str = "/media"
    owner_images_dir: str = "/owner_images"
    hermes_state_db: str = Field("", validation_alias="HERMES_STATE_DB")
    hermes_cron_dir: str = Field("", validation_alias="HERMES_CRON_DIR")
    hermes_soul_path: str = Field("", validation_alias="HERMES_SOUL_PATH")
    searxng_url: str = Field("", validation_alias="SEARXNG_URL")
    cloak_cdp_url: str = Field("", validation_alias="CLOAK_CDP_URL")
    pending_max_age_days: int = 14
    upload_max_bytes: int = 20_000_000
    proxy_max_body_bytes: int = 4_000_000
    proxy_audio_max_bytes: int = 26_000_000  # STT-прокси: лимит аудио (порядок лимита Groq whisper)

    # Фоновый ретрай упавших LLM-провайдеров (tasks/provider_retry.py).
    provider_retry_enabled: bool = True
    provider_retry_interval: float = 600.0  # дефолт для провайдеров без timing-данных (10 мин)
    provider_retry_tick: float = 60.0       # как часто воркер проверяет, кто «созрел»

    rss_poll_interval: float = 600.0

    index_batch_size: int = 50

    @property
    def procrastinate_dsn(self) -> str:
        """libpq-conninfo для Procrastinate (psycopg3): снять SQLAlchemy-диалектный префикс."""
        url = self.database_url
        for prefix in ("postgresql+asyncpg://", "postgresql+psycopg://"):
            if url.startswith(prefix):
                return "postgresql://" + url[len(prefix):]
        return url


    sse_interval: float = 3.0
    sse_max_seconds: int = 3600
    sse_max_concurrent: int = 10

    tg_bot_token: str = Field("", validation_alias="TELEGRAM_BOT_TOKEN")
    tg_target_channel: str = ""
    tg_home_channel: str = Field("", validation_alias="TELEGRAM_HOME_CHANNEL")

    # Автопубликация (обратимые флаги rollout). enabled=false → shadow: выбор/research/валидация
    # выполняются, но пост в канал НЕ уходит.
    tg_autopublish_enabled: bool = False
    tg_autopublish_require_two_domains: bool = True
    tg_autopublish_min_chars: int = 900
    tg_autopublish_max_chars: int = 3200
    tg_autopublish_allow_text_only: bool = True

    # Event-дедуп: НАСКОЛЬКО похожими должны быть заголовок+саммари, чтобы счесть это тем же
    # инфоповодом. Порог намеренно высокий — сомнение трактуем в пользу публикации: ложный «дубль»
    # заставляет агента брать тему подальше от канала (регресс 16.07.2026), а не молчать.
    event_dedup_similarity: float = 0.86
    event_dedup_window_hours: int = 72

    cors_origins: str = "http://localhost:3000"

    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
