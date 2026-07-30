# frontend-admin

## Purpose
Next.js 15 admin desk ("пульт") for the autonomous content manager: live feed, accounts,
RSS sources, posts, LLM providers, token-usage dashboard, chats with Hermes agents, cron schedule,
editorial-run history, persona (SOUL) editor, skills inventory and MCP tools
showcase. Pure presentation + light pre-validation over
the backend REST/SSE API — all business rules stay on the backend (server 409/422 shown as toasts).

## Key files
- `frontend/src/app/layout.tsx` — root layout: sidebar + `<main>` + `<Toaster />`, fonts, `lang="ru"`.
- `frontend/src/components/Sidebar.tsx` — `NAV_GROUPS` array = single source of grouped nav routes/labels/icons.
- `frontend/src/lib/api.ts` — the whole typed REST client (`api.*`), `BASE = "/api/v1"`.
- `frontend/src/lib/types.ts` — all API DTO types (~433 lines; mirror of backend schemas).
- `frontend/src/lib/use-dialog-route.ts` — `useDialogRoute(base)`: URL ↔ detail-dialog via history API.
- `frontend/src/lib/use-message-stream.ts` — `useMessageStream(enabled, afterId, onMessage)`: SSE live feed.
- `frontend/src/lib/toast.ts` — module-store toast system (`toast.error/warning/success/info`).
- `frontend/src/lib/period.ts` — `periodParam()` (date-filter serialize), `maxId()` (UUIDv7 cursor).
- `frontend/src/components/ui/*` — shadcn/OriginUI primitives (`button`, `dropdown-menu`, `Switch`,
  `Pagination`, `Toaster`, `chart`, `CodeBlock`, `ExpandingSearch`, `InlineEdit`, `SearchSelect`,
  `MultiSearchSelect`, `Pill`, `tabs`, `scroll-area`, `Modal`, `ConfirmHost`; radix-based, neutral accent→muted).
  <!-- `separator` removed: no such primitive -->
- `frontend/src/lib/confirm.ts`, `format.ts`, `usedAgo.ts`, `use-paged-slice.ts`, `utils.ts` — small helpers
  (confirm dialogs, formatting, relative time, client pagination slice, `cn`).
- `frontend/next.config.js` — `rewrites`: `/api/*` → `BACKEND_URL` (default `http://localhost:8000`).

## Entry points
Screens (each is an optional catch-all `[[...id]]/page.tsx`, so `/feed/{uuid}` deep-links resolve):
- `app/feed/[[...id]]/page.tsx` — live feed (SSE + `period`; `StatusSelect`, server filters `?status=&channel=`).
- `app/accounts/page.tsx` — accounts + bundle upload (`AddAccountDialog`).
- `app/sources/page.tsx` — RSS/web sources (server `?q=` search via `ExpandingSearch`, `InlineEdit`, Pagination).
- `app/posts/[[...id]]/page.tsx` — publications: published posts only, no tabs (draft/approval removed;
  channel is autonomous). `listPosts("posted")`; `PostDialog` edits only `posted` text (changes the
  channel via bot). `PostDialog`/`PostSources`, summary/topics.
- `app/model/[[...id]]/page.tsx` — providers (route stays `/model`; three independent tabs
  Текстовые/Эмбеддинг/Распознавание речи via `ui/tabs`, rounded-with-icons pills centered
  (MessagesSquare/Boxes/AudioLines, active = brand azure `bg-primary`), active tab in URL
  `?tab=embedding|speech` through history; list filtered by `category`;
  `ProviderRow`/`ProviderDetailDialog`/`ProviderTest`/`ProviderEditor`; per-tab empty states).
- `app/usage/[[...id]]/page.tsx` — token/request dashboard (shadcn Charts, `UsageDetailDialog`).
- `app/chat/[[...id]]/page.tsx` — 2-pane «Чаты с агентами» (personal/editorial, sessions ↔ messages).
- `app/cron/[[...id]]/page.tsx` — read-only schedule viewer (`CronDetailDialog`).
- `app/runs/[[...id]]/page.tsx` — «Прогоны редактора»: editorial-run history (`RunDetailDialog`,
  `EditorialRun`/`EditorialRunDetail`); one post per run — see modules/editorial-rails.md.
- `app/soul/page.tsx` — SOUL.md persona editor + version history/revert.
- `app/skills/page.tsx` — «Навыки»: per-instance skill inventory (`HermesInstance`/`SkillInventory`,
  repo-managed vs agent-owned tabs) — see modules/hermes.md.
- `app/tools/[[...name]]/page.tsx` — MCP tools showcase (`ToolDetailDialog`).
- `app/indexing/page.tsx` — flat read-only RAG indexer overview (`api.getIndexing` → `GET /admin/indexing`):
  stat cards (embedding model/provider, Qdrant online/offline/not-configured, backlog, current collection) +
  `indexing_runs` history table (status pill ok/пропущено/ошибка, duration, indexed/chunks, model, error).
  No live; "Обновить" refetch. See modules/indexing.md.
- `lib/api.ts::api` — single client object; every network call goes through it (except SSE stream + upload).

## Dependencies
- Backend REST: all `/api/v1/admin/*` endpoints (see `backend-api` module) via Next `rewrites` proxy.
- Backend SSE: `GET /api/v1/admin/messages/stream?after=` (live feed).
- UI libs: Tailwind v4 + shadcn/OriginUI primitives, `lucide-react` icons, Recharts v3 (`ui/chart.tsx`).
- No global state manager / data-fetching lib (no TanStack Query/Table) — plain `fetch` + local state.

## Side effects
<!-- generated, verify -->
- Network: every `api.*` call hits the backend through the `/api` rewrite proxy; mutations
  (POST/PATCH/DELETE) change server state (accounts, messages, posts, providers, feeds, SOUL).
- History: `useDialogRoute.open/close` push/replace/back on `window.history` (shallow, no remount).
- SSE: `useMessageStream` opens a long-lived `fetch` reader with `AbortController`; reconnect
  backoff `[1,2,4,8,15,30]s`; parses `event: message` / `data:` frames.
- Toasts: `toast.*` mutate a module-level store and auto-dismiss (info/success 4s, warning/error 8s).
- FormData upload: `api.uploadAccount` posts multipart (no `Content-Type` — browser sets boundary).

## Invariants / assumptions
<!-- generated, verify -->
- Business logic lives on the backend; frontend does only display + light pre-validation; server
  409/422/422-detail is surfaced verbatim through toasts (`api.errorMessage` extracts `detail`).
- Selected detail object is DERIVED from the list by URL param, not stored in separate state
  (`route.param ? list.find(x => x.id === param) : null`); modal always reflects the live list item.
- Deletion order invariant: call `route.close()` FIRST, then remove the object from the list
  (otherwise the modal reads a missing item).
- SSE cursor `afterId` is captured once at enable-time and must NOT change per message, or a
  reconnect storm ensues; the server tracks the per-connection cursor. UUIDv7 ids sort as time →
  `maxId()` gives the newest.
- Feed status/source filters are SERVER-side (`?status=&channel=`, changing = reload); only live
  SSE inserts are gated by a client predicate.
- Providers screen has three **independent** `category` tabs (chat|embedding|speech,
  `?tab=embedding|speech`). Roles (primary/fallback pill) and reorder are shown on **ALL** tabs —
  the server computes roles per-category (`provider_roles`), so each tab has its own chain; all three
  categories are consumed by chat, RAG and STT respectively. No cross-category clone/import — each tab adds providers directly.
  "Add" is category-aware: `ProviderEditor` filters the type list by the active tab's `categories`
  (from `ProviderTypeInfo.categories`). Provider models come from a DB cache: `GET .../models` is
  instant, a background `POST .../models/refresh` ("обновляется…") re-fetches live.
- Provider detail (`ProviderDetailDialog`): **model is choose-from-list only** (`SearchSelect` with
  `disabled` when the list is empty — no free-text input; without a valid key the field is dimmed).
  Key is saved **inline** on blur/Enter (no button). The reasoning dropdown shows **only for chat**
  (embeddings/speech skip it). One **unified "Проверить"** section (`ProviderTest`) for chat + embedding
  (chat → model answer, embedding → vector dims + preview); speech hides it (needs audio input). Test
  failures go to a `lib/toast` toast, NOT inline and NOT duplicated in the quota block. `SearchSelect`
  resets its search/highlight only on open (false→true) so a cooldown tick re-render no longer scrolls
  the list. `ProviderAgentAccess` reuses `MultiSearchSelect`; assignments are visible only inside the
  add/detail card, never in provider list rows. Badges (role/status/"нет модели") all use the single
  `ui/Pill` (tone = semantics).
- Lists paginate CLIENT-side (`ui/Pagination`) except feed filters; usage recent-requests too.
- Brand azure = `accent`; shadcn neutral "accent" (hover/highlight) is remapped to `muted` in
  components (else ghost/outline turn azure). New buttons go through `ui/button` `Button`.
- All new UI components use shadcn/OriginUI on Tailwind v4 `sx`-less utility classes, no styled-components.

## Failure hotspots
<!-- generated, verify -->
- SSE live feed hanging in browser while curl works: Next.js `compress` gzips/buffers the proxied
  event-stream — requires backend `Cache-Control: no-transform` (see `services/sse.py`); diagnose
  in a real browser with `Accept-Encoding: gzip`, not curl.
- `useDialogRoute` param parsing: extra path segments are treated as invalid detail (`param=null`);
  direct F5 on `/feed/{id}` relies on the optional catch-all route existing.
- Usage dashboard series: sparse rows must be stacked AREA (not bars); series keys sanitized
  `p0..pN`, label goes into CSS var `--color-<key>`; merge summary by label (recreated provider =
  new provider_id → duplicate cards otherwise).
- Deletion race: violating the close-then-remove order leaves the dialog reading a removed item.
- `BACKEND_URL` misconfig breaks the `/api` rewrite (all calls 404/proxy-fail).

## Related docs
- modules/backend-api.md
- modules/llm-proxy.md (if present)
- modules/persona.md
- modules/rss-sources.md
- modules/indexing.md

## Карта экранов после консолидации (30.07.2026)
Группа «Агенты»: `/agents` (список) → `/agents/[key]?tab=persona|tools|skills|cron`,
плюс `/chat`, `/cron`, `/runs` и `/tools` (каталог инструментов). `/soul` и `/skills` —
редиректы на вкладки агента. В группе «Сбор» добавлен `/mail` — очередь на отписку и реестр
потоков; чтения писем на экране нет намеренно.
