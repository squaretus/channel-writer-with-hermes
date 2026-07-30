import type {
  Account,
  AgentDefinition,
  AgentTool,
  MailAccount,
  MailActionResult,
  MailOverview,
  MailPreset,
  MailStream,
  MailTestResult,
  ChannelOption,
  ChatMessagesResponse,
  ChatSessionsResponse,
  CronJobRunsResponse,
  CronJobsResponse,
  EditorialRun,
  EditorialRunDetail,
  Feed,
  HermesInstance,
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
  SkillInventory,
  UsageDetail,
} from "./types";

const BASE = "/api/v1";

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
  statuses?: string[];
  channels?: string[];
  limit?: number;
}

export const api = {
  listAccounts: () => jsonFetch<Account[]>(`${BASE}/admin/accounts`),

  listAgents: () => jsonFetch<AgentDefinition[]>(`${BASE}/admin/agents`),

  getMailOverview: () => jsonFetch<MailOverview>(`${BASE}/admin/mail/overview`),

  listMailStreams: (params: { kind?: string; decision?: string } = {}) => {
    const q = new URLSearchParams();
    if (params.kind) q.set("kind", params.kind);
    if (params.decision) q.set("decision", params.decision);
    const tail = q.toString();
    return jsonFetch<MailStream[]>(`${BASE}/admin/mail/streams${tail ? `?${tail}` : ""}`);
  },

  unsubscribeMailStream: (id: string) =>
    jsonFetch<MailActionResult>(`${BASE}/admin/mail/streams/${id}/unsubscribe`, { method: "POST" }),

  keepMailStream: (id: string) =>
    jsonFetch<MailActionResult>(`${BASE}/admin/mail/streams/${id}/keep`, { method: "POST" }),

  markMailStreamUnsubscribed: (id: string) =>
    jsonFetch<MailActionResult>(`${BASE}/admin/mail/streams/${id}/mark-unsubscribed`, {
      method: "POST",
    }),

  syncMailNow: () => jsonFetch<MailActionResult>(`${BASE}/admin/mail/sync`, { method: "POST" }),

  setMailHygiene: (enabled: boolean, reason = "") =>
    jsonFetch<MailActionResult>(`${BASE}/admin/mail/hygiene`, {
      method: "POST",
      body: JSON.stringify({ enabled, reason }),
    }),

  listMailPresets: () => jsonFetch<MailPreset[]>(`${BASE}/admin/mail/presets`),

  testMailAccount: (body: {
    email: string;
    password: string;
    imap_host?: string;
    imap_port?: number;
  }) =>
    jsonFetch<MailTestResult>(`${BASE}/admin/mail/accounts/test`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  createMailAccount: (body: {
    label?: string;
    email: string;
    password: string;
    imap_host?: string;
    imap_port?: number;
  }) =>
    jsonFetch<MailAccount>(`${BASE}/admin/mail/accounts`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  updateMailAccount: (
    id: string,
    body: { label?: string; password?: string; enabled?: boolean },
  ) =>
    jsonFetch<MailActionResult>(`${BASE}/admin/mail/accounts/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  deleteMailAccount: (id: string) =>
    jsonFetch<MailActionResult>(`${BASE}/admin/mail/accounts/${id}`, { method: "DELETE" }),

  getAgentTools: (key: string, mode: string) =>
    jsonFetch<AgentTool[]>(
      `${BASE}/admin/agents/${key}/tools?mode=${encodeURIComponent(mode)}`,
    ),

  setAgentTool: (
    key: string,
    mode: string,
    tool: string,
    body: { enabled: boolean; reason: string },
  ) =>
    jsonFetch<AgentTool>(
      `${BASE}/admin/agents/${key}/tools/${encodeURIComponent(tool)}?mode=${encodeURIComponent(mode)}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),

  deleteAccount: (id: string) =>
    jsonFetch<{ ok: boolean }>(`${BASE}/admin/accounts/${id}`, { method: "DELETE" }),

  reconnectAccount: (id: string) =>
    jsonFetch<Account>(`${BASE}/admin/accounts/${id}/reconnect`, { method: "POST" }),

  uploadAccount: async (form: FormData): Promise<Account> => {
    const res = await fetch(`${BASE}/admin/accounts/upload`, { method: "POST", body: form });
    if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
    return res.json() as Promise<Account>;
  },

  deleteMessage: (id: string) =>
    jsonFetch<{ ok: boolean }>(`${BASE}/admin/messages/${id}`, { method: "DELETE" }),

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

  listChannels: () => jsonFetch<ChannelOption[]>(`${BASE}/admin/messages/channels`),

  listProviders: () => jsonFetch<LlmProvider[]>(`${BASE}/admin/llm-providers`),

  listProviderTypes: () => jsonFetch<ProviderTypeInfo[]>(`${BASE}/admin/llm-provider-types`),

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

  providerModels: (id: string) =>
    jsonFetch<ProviderModelsResponse>(`${BASE}/admin/llm-providers/${id}/models`),

  refreshProviderModels: (id: string) =>
    jsonFetch<ProviderModelsResponse>(`${BASE}/admin/llm-providers/${id}/models/refresh`, {
      method: "POST",
    }),

  moveProvider: (id: string, direction: "up" | "down") =>
    jsonFetch<LlmProvider[]>(`${BASE}/admin/llm-providers/${id}/move`, {
      method: "POST",
      body: JSON.stringify({ direction }),
    }),

  getLlmUsage: (period: string | null, sources: string[], recentLimit = 200) => {
    const params = new URLSearchParams();
    if (period) params.set("period", period);
    for (const s of sources) params.append("source", s);
    params.set("recent_limit", String(recentLimit));
    return jsonFetch<LlmUsageResponse>(`${BASE}/admin/llm-usage?${params.toString()}`);
  },

  getUsageDetail: (id: string) =>
    jsonFetch<UsageDetail>(`${BASE}/admin/llm-usage/${id}`),

  getIndexing: () => jsonFetch<IndexingOverview>(`${BASE}/admin/indexing`),

  runIndexing: () =>
    jsonFetch<{ ok: boolean; queued: boolean; detail: string }>(`${BASE}/admin/indexing/run`, {
      method: "POST",
    }),

  backfillPostTitles: () =>
    jsonFetch<{ ok: boolean; updated: number }>(`${BASE}/admin/indexing/backfill-titles`, {
      method: "POST",
    }),

  listChatSessions: (instance: HermesInstance) =>
    jsonFetch<ChatSessionsResponse>(
      `${BASE}/admin/chat/sessions?instance=${encodeURIComponent(instance)}`,
    ),

  getChatMessages: (instance: HermesInstance, sid: string, beforeId?: number) => {
    const params = new URLSearchParams({ instance });
    if (beforeId != null) params.set("before_id", String(beforeId));
    return jsonFetch<ChatMessagesResponse>(
      `${BASE}/admin/chat/sessions/${encodeURIComponent(sid)}/messages?${params.toString()}`,
    );
  },

  listCronJobs: (instance: HermesInstance) =>
    jsonFetch<CronJobsResponse>(
      `${BASE}/admin/cron/jobs?instance=${encodeURIComponent(instance)}`,
    ),

  getCronJobRuns: (instance: HermesInstance, name: string) =>
    jsonFetch<CronJobRunsResponse>(
      `${BASE}/admin/cron/jobs/${encodeURIComponent(name)}/runs?instance=${encodeURIComponent(instance)}`,
    ),

  testProvider: (id: string) =>
    jsonFetch<ProviderTestResult>(`${BASE}/admin/llm-providers/${id}/test`, { method: "POST" }),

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

  listMcpTools: () => jsonFetch<McpTool[]>(`${BASE}/admin/mcp-tools`),

  listSkills: (instance: HermesInstance) =>
    jsonFetch<SkillInventory[]>(
      `${BASE}/admin/skills?instance=${encodeURIComponent(instance)}`,
    ),

  listEditorialRuns: () => jsonFetch<EditorialRun[]>(`${BASE}/admin/editorial/runs`),

  getEditorialRun: (id: string) =>
    jsonFetch<EditorialRunDetail>(`${BASE}/admin/editorial/runs/${encodeURIComponent(id)}`),

  listPosts: (status?: string) =>
    jsonFetch<Post[]>(`${BASE}/admin/posts${status ? `?status=${status}` : ""}`),

  deletePost: (id: string) =>
    jsonFetch<{ ok: boolean; warnings: string[] }>(`${BASE}/admin/posts/${id}`, {
      method: "DELETE",
    }),

  updatePost: (id: string, body: { text: string }) =>
    jsonFetch<Post>(`${BASE}/admin/posts/${id}`, { method: "PATCH", body: JSON.stringify(body) }),

  getSoul: (instance: HermesInstance) =>
    jsonFetch<Soul>(`${BASE}/admin/soul?instance=${encodeURIComponent(instance)}`),

  updateSoul: (instance: HermesInstance, content: string) =>
    jsonFetch<Soul>(`${BASE}/admin/soul?instance=${encodeURIComponent(instance)}`, {
      method: "PUT",
      body: JSON.stringify({ content }),
    }),

  listSoulVersions: (instance: HermesInstance) =>
    jsonFetch<SoulVersionsResponse>(
      `${BASE}/admin/soul/versions?instance=${encodeURIComponent(instance)}`,
    ),

  getSoulVersion: (instance: HermesInstance, id: string) =>
    jsonFetch<SoulVersionDetail>(
      `${BASE}/admin/soul/versions/${id}?instance=${encodeURIComponent(instance)}`,
    ),

  revertSoul: (instance: HermesInstance, id: string) =>
    jsonFetch<Soul>(
      `${BASE}/admin/soul/versions/${id}/revert?instance=${encodeURIComponent(instance)}`,
      { method: "POST" },
    ),
};
