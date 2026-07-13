"""Конфигурация backend из переменных окружения (pydantic-settings)."""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # БД
    database_url: str = "postgresql+asyncpg://tgchan:tgchan@localhost:5432/tgchan"

    # Аккаунт-бандл для сида (Срез 1 — один аккаунт). Путь относительно cwd backend.
    bundle_dir: str = "../parse_tg"
    # Реальные значения приходят из .env (ACCOUNT_ID/ACCOUNT_LABEL); дефолты — плейсхолдеры.
    account_id: str = ""
    account_label: str = ""
    # Прокси: пользователь выбрал гонять без прокси (протух). Тип — socks5, если включат.
    use_proxy: bool = False
    proxy_type: str = "socks5"

    # Каталог для загруженных бандлов аккаунтов (writable volume backend↔listener).
    # Native-dev: относительно cwd backend; Docker: /bundles (см. .env).
    bundles_dir: str = "../bundles"

    # Listener
    listener_wait_time: float = 1.0
    # Как часто listener пересобирает пул (подхватывает добавленные / снимает удалённые аккаунты).
    reconcile_interval: float = 10.0
    # Каталог для скачанных медиа (общий volume backend↔listener). Backend отдаёт из него статику.
    media_dir: str = "/media"
    # Каталог с картинками, которые владелец прислал боту в чат (общий volume hermes↔mcp): Hermes кэширует
    # туда входящие фото, тул latest_owner_image отдаёт свежую — для publish/edit_post (заменить картинку поста).
    owner_images_dir: str = "/owner_images"
    # SQLite state.db Hermes на общем томе (симлинк из ~/.hermes): админ-чат читает переписку
    # напрямую, read-only. Пусто/нет файла → страница чата отдаёт unavailable-заглушку.
    hermes_state_db: str = Field("", validation_alias="HERMES_STATE_DB")
    # Каталог cron-конфига Hermes (jobs.json) на том же томе (симлинк из ~/.hermes/cron): экран
    # «Расписание» читает задачи read-only. Пусто/нет файла → unavailable-заглушка.
    hermes_cron_dir: str = Field("", validation_alias="HERMES_CRON_DIR")
    # SOUL.md (персона агента) на том же томе (симлинк из ~/.hermes/SOUL.md): экран «Персона» показывает
    # и правит её, MCP-тул edit_soul пишет тот же файл, hermes грузит персону в системный промпт.
    # Пусто/нет файла → unavailable-заглушка. Правка применяется со следующей сессии агента.
    hermes_soul_path: str = Field("", validation_alias="HERMES_SOUL_PATH")
    # Self-hosted SearXNG для нашего web_search MCP-тула (нативный web_search Hermes выкидывается его гейтингом).
    searxng_url: str = Field("", validation_alias="SEARXNG_URL")
    # CloakBrowser (сервис cloakserve, CDP на :9222) — основной фетчер read_url: рендерит JS и обходит
    # бот-защиты, которые блокируют простой httpx. Пусто → read_url уходит на httpx-фолбэк (нативный запуск/тесты).
    cloak_cdp_url: str = Field("", validation_alias="CLOAK_CDP_URL")
    # Свежесть новостей: get_pending не отдаёт агенту pending старше N дней (иначе постит старьё из очереди).
    pending_max_age_days: int = 14
    # Не качать медиа крупнее (байт); для видео качаем только превью-thumbnail.
    media_max_bytes: int = 25_000_000
    # Лимит размера одного файла в multipart-загрузке бандла аккаунта (байт).
    upload_max_bytes: int = 20_000_000
    # Лимит размера тела запроса к llm-прокси (байт).
    proxy_max_body_bytes: int = 4_000_000

    # RSS-поллер (фоновая задача backend): как часто опрашивать включённые ленты (сек).
    rss_poll_interval: float = 600.0

    # Индексатор (воркер): сколько messages брать за один прогон скана.
    index_batch_size: int = 50

    @property
    def procrastinate_dsn(self) -> str:
        """libpq-conninfo для Procrastinate (psycopg3): снять SQLAlchemy-диалектный префикс."""
        url = self.database_url
        for prefix in ("postgresql+asyncpg://", "postgresql+psycopg://"):
            if url.startswith(prefix):
                return "postgresql://" + url[len(prefix):]
        return url

    # Quota-монитор: как часто пробовать провайдеров минимальным запросом (сек). Экономно —
    # провайдеры с крошечным дневным лимитом лучше выключать из опроса (monitor_enabled=false).
    quota_probe_interval: float = 300.0

    # SSE (по паттерну blik: интервал опроса, лимит жизни стрима, cap конкурентности)
    sse_interval: float = 3.0
    sse_max_seconds: int = 3600
    sse_max_concurrent: int = 10

    # Постинг ботом (Срез 2). Пусто → tg_post вернёт «не настроено» (безопасный no-op).
    # Токен — то же имя, что читает Hermes (TELEGRAM_BOT_TOKEN), чтобы не дублировать значение в .env.
    tg_bot_token: str = Field("", validation_alias="TELEGRAM_BOT_TOKEN")
    tg_target_channel: str = ""
    # Личка владельца (тот же id, что home channel Hermes): save_draft/edit_draft шлют туда
    # черновик на одобрение ОТДЕЛЬНЫМИ сообщениями ботом — модель пост не перепечатывает.
    tg_home_channel: str = Field("", validation_alias="TELEGRAM_HOME_CHANNEL")

    # CORS для дев-фронта
    cors_origins: str = "http://localhost:3000"

    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
