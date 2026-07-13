import type {
  Account,
  ChannelOption,
  ChatMessagesResponse,
  ChatSessionsResponse,
  CronJobRunsResponse,
  CronJobsResponse,
  Feed,
  IndexingOverview,
  LlmProvider,
  LlmProviderInput,
  LlmUsageResponse,
  ProviderCategory,
  ProviderModelsResponse,
  McpTool,
  Message,
  Post,
  ProviderTestResult,
  ProviderTypeInfo,
  Soul,
  SoulVersionDetail,
  SoulVersionsResponse,
  UsageDetail,
} from "./types";

const BASE = "/api/v1";

// Из FastAPI-ошибки достаём человекочитаемый detail (409/422 с бэка идут в тосты как есть).
function errorMessage(status: number, raw: string): string {
  try {
    const j = JSON.parse(raw) as { detail?: unknown };
    if (typeof j.detail === "string") return `${status}: ${j.detail}`;
  } catch {
    /* не JSON — отдаём сырой текст */
  }
  return `${status}: ${raw}`;
}

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) throw new Error(errorMessage(res.status, await res.text()));
  return res.json() as Promise<T>;
}

export interface MessagesQuery {
  period?: string | null;
  account_id?: string | null;
  statuses?: string[]; // серверный мульти-фильтр: ?status=a&status=b
  channels?: string[]; // серверный мульти-фильтр по channel_key
  limit?: number;
}

export const api = {
  listAccounts: () => jsonFetch<Account[]>(`${BASE}/admin/accounts`),

  deleteAccount: (id: string) =>
    jsonFetch<{ ok: boolean }>(`${BASE}/admin/accounts/${id}`, { method: "DELETE" }),

  createAccount: (body: {
    label: string;
    bundle_dir: string;
    account_ref: string;
    use_proxy?: boolean;
    proxy_type?: string;
  }) => jsonFetch<Account>(`${BASE}/admin/accounts`, { method: "POST", body: JSON.stringify(body) }),

  // Онбординг из бандла: multipart, без Content-Type (браузер сам проставит boundary).
  uploadAccount: async (form: FormData): Promise<Account> => {
    const res = await fetch(`${BASE}/admin/accounts/upload`, { method: "POST", body: form });
    if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
    return res.json() as Promise<Account>;
  },

  deleteMessage: (id: string) =>
    jsonFetch<{ ok: boolean }>(`${BASE}/admin/messages/${id}`, { method: "DELETE" }),

  // Inline-смена статуса новости из ленты (без кнопок сохранения)
  updateMessage: (id: string, body: { status: string }) =>
    jsonFetch<Message>(`${BASE}/admin/messages/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  listMessages: (q: MessagesQuery) => {
    const params = new URLSearchParams();
    if (q.period) params.set("period", q.period);
    if (q.account_id) params.set("account_id", q.account_id);
    for (const s of q.statuses ?? []) params.append("status", s);
    for (const c of q.channels ?? []) params.append("channel", c);
    if (q.limit) params.set("limit", String(q.limit));
    return jsonFetch<Message[]>(`${BASE}/admin/messages?${params.toString()}`);
  },

  // Опции фильтра «Источники»: уникальные каналы/ленты из всей таблицы (не из окна выборки)
  listChannels: () => jsonFetch<ChannelOption[]>(`${BASE}/admin/messages/channels`),

  // LLM-провайдеры: порядок и роли (primary/fallback, quota-aware) считает СЕРВЕР
  listProviders: () => jsonFetch<LlmProvider[]>(`${BASE}/admin/llm-providers`),

  // Реестр типов провайдеров (форма добавления строится по нему)
  listProviderTypes: () => jsonFetch<ProviderTypeInfo[]>(`${BASE}/admin/llm-provider-types`),

  // Модели по типу+ключу(+base_url)+категории ДО сохранения провайдера (автозагрузка в форме).
  // POST — чтобы ключ не попадал в URL/логи.
  providerTypeModels: (
    typeId: string,
    body: { api_key?: string; base_url?: string; category?: ProviderCategory },
  ) =>
    jsonFetch<ProviderModelsResponse>(`${BASE}/admin/llm-provider-types/${typeId}/models`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  createProvider: (body: LlmProviderInput) =>
    jsonFetch<LlmProvider>(`${BASE}/admin/llm-providers`, { method: "POST", body: JSON.stringify(body) }),

  updateProvider: (id: string, body: Partial<LlmProviderInput>) =>
    jsonFetch<LlmProvider>(`${BASE}/admin/llm-providers/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  deleteProvider: (id: string) =>
    fetch(`${BASE}/admin/llm-providers/${id}`, { method: "DELETE" }).then((r) => {
      if (!r.ok) throw new Error(`${r.status}`);
    }),

  // Модели провайдера ИЗ КЭША БД (мгновенно, без сети). Свежесть держит refreshProviderModels.
  providerModels: (id: string) =>
    jsonFetch<ProviderModelsResponse>(`${BASE}/admin/llm-providers/${id}/models`),

  // Фоновое обновление кэша моделей (живой запрос) — фронт зовёт при открытии модалки провайдера.
  refreshProviderModels: (id: string) =>
    jsonFetch<ProviderModelsResponse>(`${BASE}/admin/llm-providers/${id}/models/refresh`, {
      method: "POST",
    }),

  // Атомарный сдвиг в цепочке фолбэка (сервер владеет позициями); ответ — весь список с ролями
  moveProvider: (id: string, direction: "up" | "down") =>
    jsonFetch<LlmProvider[]>(`${BASE}/admin/llm-providers/${id}/move`, {
      method: "POST",
      body: JSON.stringify({ direction }),
    }),

  // Дашборд «Использование»: свод/таймлайн/последние запросы по провайдерам.
  // recentLimit — сколько последних запросов забрать (листаются клиентски, паттерн ленты).
  getLlmUsage: (period: string | null, sources: string[], recentLimit = 200) => {
    const params = new URLSearchParams();
    if (period) params.set("period", period);
    for (const s of sources) params.append("source", s);
    params.set("recent_limit", String(recentLimit));
    return jsonFetch<LlmUsageResponse>(`${BASE}/admin/llm-usage?${params.toString()}`);
  },

  // Деталка запроса (клик по строке «Последних запросов»): тела запроса/ответа (у ошибок)
  getUsageDetail: (id: string) =>
    jsonFetch<UsageDetail>(`${BASE}/admin/llm-usage/${id}`),

  // Индексация (RAG): статус фонового индексатора новостей + история прогонов
  getIndexing: () => jsonFetch<IndexingOverview>(`${BASE}/admin/indexing`),

  // Ручной запуск индексатора «сейчас» (ставит задачу в очередь Procrastinate; дубли не плодит)
  runIndexing: () =>
    jsonFetch<{ ok: boolean; queued: boolean; detail: string }>(`${BASE}/admin/indexing/run`, {
      method: "POST",
    }),

  // Разовый бэкфилл заголовков постам, созданным до title-only фичи (из источника-новости)
  backfillPostTitles: () =>
    jsonFetch<{ ok: boolean; updated: number }>(`${BASE}/admin/indexing/backfill-titles`, {
      method: "POST",
    }),

  // Админ-чат: список сессий Hermes (TG-диалог + cron-прогоны) из state.db
  listChatSessions: () =>
    jsonFetch<ChatSessionsResponse>(`${BASE}/admin/chat/sessions`),

  // Сообщения сессии; beforeId — курсор «Показать раньше» (листаем хвост назад)
  getChatMessages: (sid: string, beforeId?: number) => {
    const q = beforeId != null ? `?before_id=${beforeId}` : "";
    return jsonFetch<ChatMessagesResponse>(
      `${BASE}/admin/chat/sessions/${encodeURIComponent(sid)}/messages${q}`,
    );
  },

  // Расписание: cron-задачи агента (read-only; правка — через чат с ботом)
  listCronJobs: () => jsonFetch<CronJobsResponse>(`${BASE}/admin/cron/jobs`),

  // История прогонов задачи (cron-сессии → линк в «Админ-чат»)
  getCronJobRuns: (name: string) =>
    jsonFetch<CronJobRunsResponse>(`${BASE}/admin/cron/jobs/${encodeURIComponent(name)}/runs`),

  // Живой тест провайдера: минимальный вопрос к LLM → ответ модели + latency
  testProvider: (id: string) =>
    jsonFetch<ProviderTestResult>(`${BASE}/admin/llm-providers/${id}/test`, { method: "POST" }),

  // RSS/веб-источники (единая лента с TG; Hacker News и т.п. — как RSS); q — поиск по url/названию
  listFeeds: (q?: string) =>
    jsonFetch<Feed[]>(
      `${BASE}/admin/feeds${q?.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`,
    ),

  createFeed: (body: { url: string; title?: string; enabled?: boolean }) =>
    jsonFetch<Feed>(`${BASE}/admin/feeds`, { method: "POST", body: JSON.stringify(body) }),

  updateFeed: (id: string, body: { url?: string; title?: string; enabled?: boolean }) =>
    jsonFetch<Feed>(`${BASE}/admin/feeds/${id}`, { method: "PATCH", body: JSON.stringify(body) }),

  deleteFeed: (id: string) =>
    fetch(`${BASE}/admin/feeds/${id}`, { method: "DELETE" }).then((r) => {
      if (!r.ok) throw new Error(`${r.status}`);
    }),

  // MCP-тулы Hermes (витрина «Инструменты» — живой реестр FastMCP)
  listMcpTools: () => jsonFetch<McpTool[]>(`${BASE}/admin/mcp-tools`),

  // Публикации: черновики / опубликованные посты (со списком источников)
  listPosts: (status?: string) =>
    jsonFetch<Post[]>(`${BASE}/admin/posts${status ? `?status=${status}` : ""}`),

  // Полное удаление поста: опубликованный — и из канала ботом; черновик — только из БД
  deletePost: (id: string) =>
    jsonFetch<{ ok: boolean; warnings: string[] }>(`${BASE}/admin/posts/${id}`, {
      method: "DELETE",
    }),

  // Правка ТОЛЬКО текста поста (у опубликованного — и в канале ботом)
  updatePost: (id: string, body: { text: string }) =>
    jsonFetch<Post>(`${BASE}/admin/posts/${id}`, { method: "PATCH", body: JSON.stringify(body) }),

  // Персона (SOUL.md агента): текущий текст с общего тома (правка применяется со след. сессии)
  getSoul: () => jsonFetch<Soul>(`${BASE}/admin/soul`),

  // Правка владельцем (422 на пусто/над лимитом/инъекцию — покажем тостом)
  updateSoul: (content: string) =>
    jsonFetch<Soul>(`${BASE}/admin/soul`, { method: "PUT", body: JSON.stringify({ content }) }),

  // История версий SOUL (автор owner|agent + время) для отката
  listSoulVersions: () => jsonFetch<SoulVersionsResponse>(`${BASE}/admin/soul/versions`),

  // Контент конкретной версии (для просмотра перед откатом)
  getSoulVersion: (id: string) => jsonFetch<SoulVersionDetail>(`${BASE}/admin/soul/versions/${id}`),

  // Откат к версии: её текст становится текущим (пишется новой версией)
  revertSoul: (id: string) =>
    jsonFetch<Soul>(`${BASE}/admin/soul/versions/${id}/revert`, { method: "POST" }),
};
