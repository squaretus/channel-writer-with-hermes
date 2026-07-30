export interface Account {
  id: string;
  label: string;
  account_ref: string;
  use_proxy: boolean;
  proxy_type: string;
  status: string; 
  last_error: string | null;
  tg_user_id: string | null;
  tg_username: string | null;
  added_at: string;
  updated_at: string;
}

export interface ProviderTypeInfo {
  id: string; 
  title: string;
  base_url: string | null; 
  base_url_editable: boolean;
  needs_key: boolean;
  token_param: string; 
  supports_extra_params: boolean;
  categories: string[]; 
}

export type ProviderCategory = "chat" | "embedding" | "speech";

export type HermesInstance = "personal" | "editorial";

/** Режим работы агента. Внутри это MCP-профиль, но владельцу слово «профиль» не показываем. */
export interface AgentMode {
  profile: string;
  label: string;
}

export interface AgentDefinition {
  key: HermesInstance;
  label: string;
  modes: AgentMode[];
}

export interface AgentTool {
  name: string;
  category: string;
  description: string;
  last_used_at: string | null;
  enabled: boolean;
  reason: string;
}

export interface LlmProvider {
  id: string;
  label: string;
  provider_type: string; 
  category: ProviderCategory; 
  extra_params: Record<string, unknown>; 
  base_url: string;
  model: string;
  max_tokens: number | null;
  position: number;
  enabled: boolean;
  reasoning_effort: string; 
  created_at: string;
  api_key_set: boolean;
  api_key_head: string;

  role: "primary" | "fallback" | "no_key" | "disabled" | null;
  role_index: number | null; 
  status: string; 
  status_detail: string;
  cooldown_until: string | null;
  remaining_requests: number | null;
  remaining_tokens: number | null;
  limit_requests: number | null;
  limit_tokens: number | null;
  checked_at: string | null;
  monitor_enabled: boolean;
  models_fetched_at: string | null; 
  agents: HermesInstance[];
}

export interface LlmProviderInput {
  label: string;
  provider_type: string;
  category?: ProviderCategory; 
  base_url?: string;
  api_key?: string;
  model: string;
  max_tokens?: number | null;
  enabled?: boolean;
  extra_params?: Record<string, unknown>;
  agents?: HermesInstance[];
}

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
  src?: string; 
  tg?: string;
}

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
  status: string; 
  received_at: string;
  created_at: string;
}

export interface PostSource {
  message_id: string;
  url: string | null;
  channel: string | null;
}

export interface Post {
  id: string;
  status: string; 
  text: string;
  created_at: string;
  channel_url: string | null; 
  sources: PostSource[]; 
  has_media: boolean;
  summary: string | null; 
  topics: string[]; 
}

export interface UsageSummaryItem {
  provider_id: string | null; 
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
  source: string; 
  status_code: number; 
  streamed: boolean;
  latency_ms: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  error_detail: string; 
  has_bodies: boolean; 
}

export interface LlmUsageResponse {
  bucket: "hour" | "day"; 
  summary: UsageSummaryItem[];
  timeline: UsageTimelinePoint[];
  recent: UsageRecentItem[];
}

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

export interface ChatSession {
  id: string;
  source: string; 
  user_id: string | null;
  chat_id: string | null;
  chat_type: string | null; 
  display_name: string | null;
  title: string | null;
  model: string | null;
  started_at: string;
  ended_at: string | null;
  message_count: number;
}

export interface ChatToolCall {
  name: string;
  arguments: string; 
}

export interface ChatMessage {
  id: number;
  role: string; 
  content: string;
  tool_name: string | null;
  tool_calls: ChatToolCall[];
  reasoning: string; 
  timestamp: string;
  platform_message_id: string | null; 
  finish_reason: string | null;
}

export interface ChatSessionsResponse {
  sessions: ChatSession[];
  unavailable: boolean; 
}

export interface ChatMessagesResponse {
  messages: ChatMessage[];
  has_more: boolean; 
  unavailable: boolean;
}

export interface CronSchedule {
  kind: string | null; 
  minutes: number | null;
  expr: string | null;
  display: string | null;
}

export interface CronJob {
  id: string | null;
  name: string;
  prompt: string; 
  schedule: CronSchedule;
  friendly: string; 
  enabled: boolean;
  state: string | null; 
  paused_at: string | null;
  deliver: string | null; 
  next_run_at: string | null;
  last_run_at: string | null;
  last_status: string | null; 
  last_error: string;
  last_delivery_error: string;
  created_at: string | null;
}

export interface CronJobsResponse {
  jobs: CronJob[];
  unavailable: boolean; 
}

export interface CronJobRun {
  session_id: string; 
  title: string;
  started_at: string | null;
}

export interface CronJobRunsResponse {
  runs: CronJobRun[];
}

export interface Soul {
  content: string;
  char_count: number;
  cap: number; 
  unavailable: boolean; 
}

export interface SoulVersion {
  id: string;
  instance: HermesInstance;
  author: string; 
  note: string | null; 
  char_count: number;
  created_at: string;
}

export interface SoulVersionsResponse {
  versions: SoulVersion[];
}

export interface SoulVersionDetail extends SoulVersion {
  content: string;
}

export interface ProviderTestResult {
  ok: boolean;
  kind?: string; 
  content?: string | null; 
  embedding_dims?: number | null; 
  embedding_preview?: number[] | null; 
  error?: string | null;
  latency_ms?: number | null;
}

export interface IndexingStatus {
  embedding_provider: string | null; 
  embedding_model: string | null;
  collection: string | null; 
  qdrant_ok: boolean; 
  backlog: number; 
}

export interface IndexingRun {
  id: string;
  started_at: string;
  finished_at: string | null;
  status: string; 
  messages_indexed: number; 
  posted_reindexed: number; 
  chunks: number; 
  model: string | null;
  collection: string | null;
  backlog_before: number;
  error: string;
}

export interface IndexingOverview {
  status: IndexingStatus;
  runs: IndexingRun[];
}

export interface McpToolParamSchema {
  type?: string;
  properties?: Record<
    string,
    { type?: string; description?: string; title?: string; anyOf?: { type?: string }[]; default?: unknown }
  >;
  required?: string[];
}

export interface McpTool {
  name: string;
  category: string;
  description: string;
  parameters: McpToolParamSchema;
  last_used_at: string | null; 
  source: string; 
  profiles: string[];
}

export interface EditorialRun {
  id: string;
  kind: string;
  origin: string;
  slot_started_at: string;
  status: string;
  outcome: string;
  decision: string;
  model_route: string;
  dedup_verdict: string;
  publish_attempts: number;
  candidate_count: number;
  post_id: string | null;
  post_url: string | null;
  opened_at: string;
  closed_at: string | null;
}

export interface EditorialRunDetail extends EditorialRun {
  candidates_shown: Array<{ id?: string; channel?: string; title?: string }>;
  feed_shape: Record<string, unknown>;
  selected_message_ids: string[];
  rationale: string;
  rejections: Array<{ outcome?: string; detail?: string }>;
  research_evidence: Array<{
    claim?: string;
    research_ref?: string;
    support_quote?: string;
    content_hash?: string;
  }>;
  shadow_preview_text: string;
  shadow_preview_sources: Array<{
    title?: string;
    url?: string;
    domain?: string;
  }>;
  shadow_preview_media_path: string;
  image_receipt: {
    image_ref: string;
    status: string;
    aspect_ratio: string;
    provider: string;
    model: string;
    content_hash: string;
    error: string;
    created_at: string;
    completed_at: string | null;
  } | null;
  error: string;
}

export interface SkillInventory {
  name: string;
  instance: HermesInstance;
  ownership: "repo-managed" | "bundled" | "installed" | "agent-learned" | "manual";
  version: string;
  source: string;
  content_hash: string;
  state: string;
  pinned: boolean;
  created_at: string | null;
  last_used_at: string | null;
  updated_at: string;
}

export interface MailAccount {
  id: string;
  label: string;
  email: string;
  enabled: boolean;
  last_sync_at: string | null;
  last_error: string;
  total_messages: number;
  without_body: number;
  folders: number;
  imap_host: string;
  provider: string;
}

export interface MailStream {
  id: string;
  stream_key: string;
  display_name: string;
  kind: string;
  msg_count: number;
  unread_count: number;
  spam_count: number;
  first_seen_at: string | null;
  last_seen_at: string | null;
  unsubscribe_url: string | null;
  unsubscribe_mailto: string | null;
  one_click: boolean;
  decision: string | null;
  can_one_click: boolean;
  blocked_reason: string;
}

export interface MailOverview {
  hygiene_enabled: boolean;
  secret_key_ready: boolean;
  accounts: MailAccount[];
  queued: number;
}

export interface MailPreset {
  provider: string;
  title: string;
  imap_host: string;
  imap_port: number;
  hint: string;
}

export interface MailFolderProbe {
  name: string;
  role: string;
}

export interface MailTestResult {
  ok: boolean;
  error: string;
  folders: MailFolderProbe[];
  warnings: string[];
}

export interface MailActionResult {
  ok: boolean;
  error: string;
}
