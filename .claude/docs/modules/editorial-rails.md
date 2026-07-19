# Editorial rails (autonomous editor boundaries)

## Purpose
Keep the autonomous editor inside safe boundaries **without deciding for it**. The backend enforces
exactly three rails: the same material is not published twice (`event_dedup`), one post leaves per
pass (`editorial_runs`), and sources are real external URLs the agent actually read (`research_sources`,
1..N of them). Everything else (topic, angle, depth, structure, length, tone, and the choice to
publish nothing) belongs to the agent — hints are delivered as warnings, never as blocks.

This module exists because the previous design got the line wrong: the backend judged *topics* and
the agent was left to obey an algorithm. The later over-correction (evidence ledger, fact-rails,
style-lint, two-domain requirement, fail-closed `unknown` dedup) was also removed — those gates
decided content instead of protecting the invariant. The single content-level block that remains is
`duplicate_event`.

## Why (production regression, 16.07.2026)
The channel published Stranger Things, a sugar-molecule astronomy story and VK/RuStore blocking —
all off-topic for an AI/tech channel. Cron trace 11:02–11:05:

```
11:02:49  OnePlus            → duplicate_topic → stop_without_post
11:03:42  xAI Grok Build     → duplicate_topic → stop_without_post
11:04:44  Oversight Board/AI → duplicate_topic → stop_without_post
11:05:35  Stranger Things    → published ✓
```

`posts.overlapping_recent_post` counted a duplicate when **any single tag** overlapped a post from
the last 24h. AI stories share generic tags (`ai`, `google`, `open-source`), so every second AI story
of the day was a "duplicate". Stranger Things had `netflix`/`vhs`/`nostalgia`, which overlapped with
nothing **precisely because it was off-topic** — the gate selected *for* stories furthest from the
channel. Two days: 18 `duplicate_topic` rejections vs 9 publishes.

The fix is not a better topic filter. A topic filter is the same mistake in a new place.

## Key files
- `backend/app/services/event_dedup.py` — the dedup verdict
- `backend/app/services/editorial_runs.py` + `backend/app/models/editorial_run.py` — pass state
- `backend/app/services/editorial_feed.py` — source diversification
- `backend/app/mcp/tools/editorial_feed.py` — opens the pass, returns the feed
- `backend/app/mcp/tools/publish_researched_post.py` — requires `run_id`
- `backend/app/services/autopublish.py` — wires the rails together (single content block: `duplicate_event`)
- `backend/app/services/research_sources.py` — source normalization (1..N, one per domain, no Telegram)
- `backend/app/services/editorial_evidence.py` — now only `snapshot_text` (bounded read_url snapshot)
- `backend/app/services/editorial_images.py` — one-shot trusted generated-media receipts
- `backend/alembic/versions/0027..0034` — instances, supervisor, routes, slots, images, audited
  supervisor modes/skill selection and persisted shadow previews

## Rail 1 — same material, not same topic
`event_dedup.check_event()` returns a **two-state** verdict `clear | duplicate`. It blocks only a
real repeat of the same material, most reliable first:

1. `same_source` — a source message already backs a published post (via `post_sources`). Deterministic.
2. `same_url` — same canonical article. `research_sources.canonical_url()` collapses utm-params,
   `/amp/`, `www.`, fragments; meaningful query (article id) is preserved.
3. Semantic (`_check_semantic`): PostgreSQL pg_trgm candidate retrieval over `title + summary` in a
   72h window, plus optional Qdrant/embedding rerank. Only a high score (`_PG_DUPLICATE_THRESHOLD`,
   vector `≥0.86`) yields `duplicate`.

**Topic/entity overlap no longer blocks.** The old `same_event_topics` tag-shingle layer, the
`_TOPIC_STOPWORDS` list and the `duplicate_topic` failure mode are **gone** — a new standalone
material may mention a recently-covered topic. A single broad tag never decided; now no tag decides.

**No fail-closed `unknown`.** When the semantic layer is unavailable or ambiguous, the verdict is
`clear` (publish), not the old `blocked_dedup_unavailable`. Doubt is resolved in favour of publishing:
a false "duplicate" used to push the agent toward off-topic stories (regression 16.07.2026). pg_trgm
errors still `rollback` first (else later queries fail with `PendingRollbackError`), then fall to `clear`.

После duplicate агент вправе взять другого действительно сильного кандидата либо явно завершить slot
без поста. Рельса не требует «найти хоть что-нибудь» и не выталкивает его в off-topic.

**The only path into the channel checks.** Autonomous `publish_researched_post` hard-blocks on
`duplicate` — the single content-level block. The draft/approval path (`save_draft` / `approve_draft`)
was removed entirely (the channel is autonomous); owner edits go through `edit_post` on an already
`posted` post, not a pre-publish approval gate.

## Rail 2 — one post per hour is paced by cron, not blocked by the DB

`editorial_runs` держит state server-side; unique `(kind, origin, slot_started_at)` не позволяет
повторному cron tick/tool call открыть второй run в том же UTC-часе. **Но публикацию это больше НЕ
блокирует жёстко**: миграция `0037` сняла UNIQUE с `posts.editorial_run_id` и `posts.autopublish_key`,
outcomes `run_closed` и `slot_already_reserved` убраны из `autopublish.py`. Один пост в час теперь
держит сам почасовой cron; повторный идентичный пост отсекает дедуп по уже `posted`.

```
selecting → researching → publish_attempted → published | skipped | closed
```

- `editorial_feed` идемпотентно открывает или возвращает текущий slot и `run_id`; забытый открытый
  run следующего слота становится `abandoned`. **Kill-switch (`editorial_enabled`) и posting-config
  проверяются в начале прохода** — до сбора ленты и цикла ресёрча: выключенный/ненастроенный редактор
  не тратит research, `editorial_feed` возвращает `{ok: False, next_action: "stop"}`.
- `publish_researched_post` requires a valid `run_id`, но грузит проход через `run_by_id` (НЕ
  `get_open_run`): **закрытый проход не блокирует** — идемпотентность обеспечивает дедуп по `posted`,
  а не констрейнт. Нет `run_id` → `outcome: "no_run"`.
- **A rejection does NOT close the run** — the agent may take the next candidate. On 16.07 it walked
  four candidates in one pass; that is ordinary editorial work. There is **no attempt cap**
  (`MAX_PUBLISH_ATTEMPTS`/`attempts_exhausted` removed): the hourly cron sets the pace. `record_attempt`
  now only soft-logs the rejection reason.
- `finish_editorial_run` обязательно отличает осознанный skip от crash/abandoned.
- Канал автономный — draft/approval path и owner-facing `editorial-interactive` draft-тулов больше нет.

The table doubles as observability: `candidates_shown`, `feed_shape`, `selected_message_ids`,
`rationale` (the agent's own justification — recorded, never a gate), `rejections`, `outcome` and
the exact `shadow_preview_text/sources/media_path` when Telegram sending is disabled.

## Affordance — a wide, honest feed
`editorial_feed` is **not** a filter. Hacker News supplied 763 of ~1500 pending items and took ~60%
of a 12-item window ("British Steel taken into public ownership", "SpaceX stock slides"); the
AI-native channels drowned. `editorial_feed.diversify()` round-robins by `channel_key` so every
source gets a voice (`max_per_source`, relaxed when material is thin), and `feed_shape` reports the
skew **to the agent** instead of hiding it. No scoring, no topical selection, no drop.

Sources stay subscribed. Skew is a representation problem, not a subscription problem — do not
"fix" it by disabling feeds.

`messages.source_type=tg|rss` records only the input transport. Telegram listener and RSS candidates
enter the same feed and follow the same research path: read the complete candidate, `web_search`, then
multiple successful `read_url` calls. There is no source-role classifier, domain allowlist or different
trust policy by transport. `t.me` itself is not a public research URL; it points back to the signal
rather than an independently read external material.

## Rail 3 — sources are real external URLs the agent read

`read_url` stores a bounded text snapshot/hash and returns an opaque `research_ref`; publish accepts
refs, never model-invented URLs. `research_sources.normalize_sources()` keeps valid public sources —
http/https only, no fragment, no Telegram domains, one per domain, non-empty title ≤120 chars — and
routes the rest into `errors`. **Backend does not cap or floor the count**: `_MAX_SOURCES=3`,
`too_many_sources`, `distinct_domains` and the two-domain requirement (`require_two_domains`) are all
**removed** — as many sources as the agent actually read (1..N) go into the footer. Backend verifies
provenance only, not journalistic authority or diversity: reliability, contradictions and whether the
material is worth publishing remain the editor's judgment.

The evidence subsystem is gone: publish still accepts an `evidence` argument for compatibility but no
longer validates it (no `support_quote`/`quote_not_in_snapshot` check, no evidence ledger). `editorial_fact_rails`
(announced/available/released contradiction check) and `post_style_lint` (length/CJK/scaffolding/two-domain
gate) were **deleted** — those were content decisions. Length, structure, tone and scaffolding are the
agent's; the only content block left in `autopublish` is `duplicate_event`.

## Gotchas
- **`read_url` receipts live 24h.** With the evidence/two-domain gate gone, a stale ref no longer
  surfaces as `insufficient_source_domains`/`stale_research` + `stop_without_post`; `resolve_research_refs`
  simply drops refs older than 24h. The `reread_sources` next_action and `_REF_PROBLEMS` handling were removed.
- **`autopublish_key` + `editorial_run_id` are cleared on send failure** (post row → `failed`),
  otherwise a network blip made a story look permanently published. With the UNIQUEs dropped (0037)
  this is no longer a hard reservation, but the columns are still nulled so retries stay clean.
- **Post embedding = title + summary** (`TEXT_SCHEMA_VERSION` in `embeddings.py`, carried in
  `indexed_by`): by title alone "Anthropic launches X" and "Anthropic raises a round" are nearly
  identical. Changing the composition bumps the version → automatic reindex through the normal backlog.
- **After rebuilding MCP recreate the matching Hermes service** — gateway caches `tools/list` and
  would hand the agent the old `publish_researched_post` schema without `run_id`.

## Related
- Channel character lives in `hermes/SOUL.editorial.md` + `channel-profile.md` (context for judgement,
  not a topic allowlist); the pass workflow is `hermes/skills/news-autopublisher/SKILL.md`.
- `persona.md` — SOUL is now rolled out from the repository on every start.
- The owner-in-the-loop draft/approval path no longer exists — the channel publishes autonomously;
  owner post editing is `edit_post` / admin `PATCH` on already-`posted` posts (see `mcp.md`).
