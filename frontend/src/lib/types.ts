export interface Account {
  id: string;
  label: string;
  account_ref: string;
  use_proxy: boolean;
  proxy_type: string;
  status: string; // online | offline | error
  last_error: string | null;
  tg_user_id: string | null;
  tg_username: string | null;
  added_at: string;
  updated_at: string;
}

// Тип провайдера из серверного реестра (GET /admin/llm-provider-types) — форма добавления
// строится по нему: фиксированный/дефолтный base_url, нужен ли ключ, подпись поля капа токенов.
export interface ProviderTypeInfo {
  id: string; // gemini | openrouter | groq | opencode | ollama | ollama_cloud | kilocode | openai_compat
  title: string;
  base_url: string | null; // фиксированный/дефолтный; null — обязателен от пользователя
  base_url_editable: boolean;
  needs_key: boolean;
  token_param: string; // max_tokens | max_completion_tokens
  supports_extra_params: boolean;
  categories: string[]; // вкладки, для которых тип годится (chat | embedding | speech)
}

export type ProviderCategory = "chat" | "embedding" | "speech";

export interface LlmProvider {
  id: string;
  label: string;
  provider_type: string; // id типа из реестра (immutable)
  category: ProviderCategory; // вкладка: чат-модели | эмбеддинг-модели (immutable)
  extra_params: Record<string, unknown>; // доп-параметры тела запроса (только openai_compat)
  base_url: string;
  model: string;
  max_tokens: number | null;
  position: number;
  enabled: boolean;
  reasoning_effort: string; // off | none | low | medium | high
  created_at: string;
  api_key_set: boolean;
  api_key_head: string;
  // Роль в цепочке — С СЕРВЕРА (quota-aware, из логики реального роутинга llm-прокси).
  role: "primary" | "fallback" | "no_key" | "disabled" | null;
  role_index: number | null; // номер фолбэка при role="fallback"
  status: string; // unknown | ok | limited | error
  status_detail: string;
  cooldown_until: string | null;
  remaining_requests: number | null;
  remaining_tokens: number | null;
  limit_requests: number | null;
  limit_tokens: number | null;
  checked_at: string | null;
  monitor_enabled: boolean;
  models_fetched_at: string | null; // когда кэш моделей обновлялся (стейл-бейдж)
}

// position клиент не задаёт: create ставит в конец, порядок меняется POST /{id}/move.
// base_url нужен только editable-типам (ollama/openai_compat) — у остальных его ставит сервер.
export interface LlmProviderInput {
  label: string;
  provider_type: string;
  category?: ProviderCategory; // на какой вкладке создаётся (chat | embedding | speech; дефолт chat)
  base_url?: string;
  api_key?: string;
  model: string;
  max_tokens?: number | null;
  enabled?: boolean;
  extra_params?: Record<string, unknown>;
}

// Ответ листинга моделей (кэш провайдера / live по типу): список + опц. ошибка + время кэша.
export interface ProviderModelsResponse {
  models: { id: string; free: boolean }[];
  error?: string | null;
  fetched_at?: string | null;
}

export interface Feed {
  id: string;
  url: string;
  title: string;
  enabled: boolean;
  last_ok_at: string | null;
  last_error: string;
  created_at: string;
}

export interface MediaItem {
  type: "photo" | "video" | "file";
  src?: string; // наш /api/v1/media/... (превью/фото)
  tg?: string;
}

// Статусы новости: Ожидает | Использовано в публикации | Отклонено | Архив (для ретро)
export type MessageStatusValue = "pending" | "posted" | "rejected" | "archived";

// Опция фильтра «Источники» ленты (GET /admin/messages/channels — вся таблица, не окно выборки)
export interface ChannelOption {
  key: string;
  title: string;
}

export interface Message {
  id: string;
  account_id: string;
  channel_key: string;
  channel_title: string;
  title: string;
  text: string;
  html: string;
  url: string;
  media: MediaItem[];
  status: string; // MessageStatusValue
  received_at: string;
  created_at: string;
}

// Новость-источник поста (has_many: пост может опираться на несколько новостей)
export interface PostSource {
  message_id: string;
  url: string | null;
  channel: string | null;
}

// Пост-публикация (витрина «Публикации»: черновики + опубликованные)
export interface Post {
  id: string;
  status: string; // draft | posted | rejected | deleted | failed
  text: string;
  created_at: string;
  channel_url: string | null; // ссылка на пост в нашем канале (у опубликованных)
  sources: PostSource[]; // новости-источники (в порядке привязки, первая — главная)
  has_media: boolean;
  summary: string | null; // память агента: краткое саммари (дедуп/нарратив)
  topics: string[]; // теги (люди/компании/темы)
}

// --- Дашборд «Использование» (GET /admin/llm-usage) ---

export interface UsageSummaryItem {
  provider_id: string | null; // null — провайдер удалён (история со снапшот-лейблом)
  provider_label: string;
  requests: number;
  errors: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface UsageTimelinePoint {
  ts: string;
  label: string;
  total_tokens: number;
  requests: number;
}

export interface UsageRecentItem {
  id: string;
  created_at: string;
  provider_label: string;
  model: string;
  source: string; // proxy | test | probe
  status_code: number; // 0 = сетевая ошибка
  streamed: boolean;
  latency_ms: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  error_detail: string; // текст ошибки (в т.ч. in-stream при статусе 200); пусто — ок
  has_bodies: boolean; // есть тела запроса/ответа → деталка покажет «что произошло»
}

export interface LlmUsageResponse {
  bucket: "hour" | "day"; // гранулярность таймлайна (выбирает сервер по длине периода)
  summary: UsageSummaryItem[];
  timeline: UsageTimelinePoint[];
  recent: UsageRecentItem[];
}

// Деталка запроса (клик по строке «Последних запросов»): мета + полные тела (непустые у ошибок)
export interface UsageDetail {
  id: string;
  created_at: string;
  provider_label: string;
  model: string;
  source: string;
  status_code: number;
  streamed: boolean;
  latency_ms: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  error_detail: string;
  request_body: string;
  response_body: string;
}

// --- Админ-чат: переписка с Hermes из SQLite state.db (GET /admin/chat/...) ---

export interface ChatSession {
  id: string;
  source: string; // telegram | cron | ...
  user_id: string | null;
  chat_id: string | null;
  chat_type: string | null; // dm | group | null (cron)
  display_name: string | null;
  title: string | null;
  model: string | null;
  started_at: string;
  ended_at: string | null;
  message_count: number;
}

export interface ChatToolCall {
  name: string;
  arguments: string; // JSON-строка как есть
}

export interface ChatMessage {
  id: number;
  role: string; // user | assistant | tool
  content: string;
  tool_name: string | null;
  tool_calls: ChatToolCall[];
  reasoning: string; // размышления модели (тумблер «служебные»)
  timestamp: string;
  platform_message_id: string | null; // id TG-сообщения (у cron нет)
  finish_reason: string | null;
}

export interface ChatSessionsResponse {
  sessions: ChatSession[];
  unavailable: boolean; // файла нет / схема state.db уехала — заглушка
}

export interface ChatMessagesResponse {
  messages: ChatMessage[];
  has_more: boolean; // есть более ранние → кнопка «Показать раньше»
  unavailable: boolean;
}

// --- Расписание: cron-задачи Hermes (read-only; GET /admin/cron/...) ---

export interface CronSchedule {
  kind: string | null; // interval | cron | once
  minutes: number | null;
  expr: string | null;
  display: string | null;
}

export interface CronJob {
  id: string | null;
  name: string;
  prompt: string; // read-only (правка — через чат с ботом)
  schedule: CronSchedule;
  friendly: string; // «каждые 3 ч» / «раз в сутки» / cron-выражение
  enabled: boolean;
  state: string | null; // scheduled | paused | ...
  paused_at: string | null;
  deliver: string | null; // telegram | local | ...
  next_run_at: string | null;
  last_run_at: string | null;
  last_status: string | null; // success | error | null (ещё не запускалась)
  last_error: string;
  last_delivery_error: string;
  created_at: string | null;
}

export interface CronJobsResponse {
  jobs: CronJob[];
  unavailable: boolean; // файла нет / схема jobs.json уехала — заглушка
}

export interface CronJobRun {
  session_id: string; // линк в «Админ-чат»: /chat/{session_id}
  title: string;
  started_at: string | null;
}

export interface CronJobRunsResponse {
  runs: CronJobRun[];
}

// --- Персона (SOUL.md агента): GET/PUT /admin/soul + история версий ---

export interface Soul {
  content: string;
  char_count: number;
  cap: number; // лимит символов (20000)
  unavailable: boolean; // путь не настроен / файла нет — заглушка
}

export interface SoulVersion {
  id: string;
  author: string; // owner | agent
  note: string | null; // напр. «откат к …»
  char_count: number;
  created_at: string;
}

export interface SoulVersionsResponse {
  versions: SoulVersion[];
}

export interface SoulVersionDetail extends SoulVersion {
  content: string;
}

// Результат единой проверки провайдера (POST /admin/llm-providers/{id}/test): chat → ответ модели,
// embedding → вектор строки; попутно обновляется quota-статус.
export interface ProviderTestResult {
  ok: boolean;
  kind?: string; // chat | embedding
  content?: string | null; // chat: ответ модели; embedding: краткое описание вектора
  embedding_dims?: number | null; // embedding: размерность вектора
  embedding_preview?: number[] | null; // embedding: первые компоненты
  error?: string | null;
  latency_ms?: number | null;
}

// --- Индексация (RAG-векторизация новостей): GET /admin/indexing ---

export interface IndexingStatus {
  embedding_provider: string | null; // активный embedding-провайдер (null → вектор не настроен)
  embedding_model: string | null;
  collection: string | null; // коллекция Qdrant текущей модели (из последнего прогона)
  qdrant_ok: boolean; // отвечает ли Qdrant (qdrant:6333 в compose-сети)
  backlog: number; // сколько новостей ждёт (пере)индексации
}

export interface IndexingRun {
  id: string;
  started_at: string;
  finished_at: string | null;
  status: string; // ok | skipped | error
  messages_indexed: number; // pending-title-вектора
  posted_reindexed: number; // posted → чанки
  chunks: number; // всего точек залито
  model: string | null;
  collection: string | null;
  backlog_before: number;
  error: string;
}

export interface IndexingOverview {
  status: IndexingStatus;
  runs: IndexingRun[];
}

// JSON-schema входа тула (pydantic): properties + required. Опциональные типы часто в anyOf.
export interface McpToolParamSchema {
  type?: string;
  properties?: Record<
    string,
    { type?: string; description?: string; title?: string; anyOf?: { type?: string }[]; default?: unknown }
  >;
  required?: string[];
}

// MCP-тул Hermes (витрина «Инструменты» — из живого реестра FastMCP)
export interface McpTool {
  name: string;
  category: string;
  description: string;
  parameters: McpToolParamSchema;
  last_used_at: string | null; // когда тул последний раз звали (null — ни разу)
  source: string; // исходник файла тула (app/mcp/tools/<имя>.py); "" — не нашли
}
