"""Конфигурация backend из переменных окружения (pydantic-settings)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

HermesInstance = Literal["personal", "editorial"]


@dataclass(frozen=True, slots=True)
class HermesPaths:
    state_db: str
    cron_dir: str
    soul_path: str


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
    editorial_generated_media_dir: str = Field(
        "/media/generated", validation_alias="EDITORIAL_GENERATED_MEDIA_DIR"
    )
    editorial_image_api_url: str = Field("", validation_alias="EDITORIAL_IMAGE_API_URL")
    editorial_image_api_key: str = Field("", validation_alias="EDITORIAL_IMAGE_API_KEY")
    editorial_image_provider: str = Field("disabled", validation_alias="EDITORIAL_IMAGE_PROVIDER")
    editorial_image_model: str = Field("", validation_alias="EDITORIAL_IMAGE_MODEL")
    editorial_image_timeout: float = 120.0
    editorial_image_max_bytes: int = 10_000_000
    hermes_state_db: str = Field("", validation_alias="HERMES_STATE_DB")
    hermes_cron_dir: str = Field("", validation_alias="HERMES_CRON_DIR")
    hermes_soul_path: str = Field("", validation_alias="HERMES_SOUL_PATH")
    hermes_personal_state_db: str = Field("", validation_alias="HERMES_PERSONAL_STATE_DB")
    hermes_personal_cron_dir: str = Field("", validation_alias="HERMES_PERSONAL_CRON_DIR")
    hermes_personal_soul_path: str = Field("", validation_alias="HERMES_PERSONAL_SOUL_PATH")
    hermes_editorial_state_db: str = Field("", validation_alias="HERMES_EDITORIAL_STATE_DB")
    hermes_editorial_cron_dir: str = Field("", validation_alias="HERMES_EDITORIAL_CRON_DIR")
    hermes_editorial_soul_path: str = Field("", validation_alias="HERMES_EDITORIAL_SOUL_PATH")
    hermes_repo_skills_dir: str = Field("", validation_alias="HERMES_REPO_SKILLS_DIR")
    mcp_hermes_instance: HermesInstance = Field("editorial", validation_alias="MCP_HERMES_INSTANCE")
    personal_mcp_token: str = Field("", validation_alias="PERSONAL_MCP_TOKEN")
    editorial_interactive_mcp_token: str = Field(
        "", validation_alias="EDITORIAL_INTERACTIVE_MCP_TOKEN"
    )
    editorial_hermes_api_url: str = Field(
        "http://hermes-editorial:8642", validation_alias="EDITORIAL_HERMES_API_URL"
    )
    editorial_hermes_api_key: str = Field("", validation_alias="EDITORIAL_HERMES_API_KEY")
    editorial_hermes_api_timeout: float = 600.0
    sandbox_approval_secret: str = Field("", validation_alias="SANDBOX_APPROVAL_SECRET")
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
    # Event-дедуп: НАСКОЛЬКО похожими должны быть заголовок+саммари, чтобы счесть это тем же
    # инфоповодом. Порог намеренно высокий — сомнение трактуем в пользу публикации: ложный «дубль»
    # заставляет агента брать тему подальше от канала (регресс 16.07.2026), а не молчать.
    event_dedup_similarity: float = 0.86
    event_dedup_window_hours: int = 72

    cors_origins: str = "http://localhost:3000"

    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def hermes_paths(self, instance: HermesInstance) -> HermesPaths:
        if instance == "personal":
            return HermesPaths(
                state_db=self.hermes_personal_state_db,
                cron_dir=self.hermes_personal_cron_dir,
                soul_path=self.hermes_personal_soul_path,
            )
        if instance == "editorial":
            return HermesPaths(
                state_db=self.hermes_editorial_state_db or self.hermes_state_db,
                cron_dir=self.hermes_editorial_cron_dir or self.hermes_cron_dir,
                soul_path=self.hermes_editorial_soul_path or self.hermes_soul_path,
            )
        raise ValueError(f"unknown Hermes instance: {instance}")


settings = Settings()
