# Editorial rails (autonomous editor boundaries)

## Purpose
Keep the autonomous editor inside safe boundaries **without deciding for it**. The backend enforces
deduplication, one post per pass, receipts from multiple external materials and narrow factual-status
checks. Everything else (topic, angle, depth, structure, length, tone, and the choice to publish
nothing) belongs to the agent.

This module exists because the previous design got the line wrong: the backend judged *topics* and
the agent was left to obey an algorithm.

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
- `backend/app/services/autopublish.py` — wires rails together
- `backend/app/services/editorial_evidence.py` — claim → receipt snapshot quote verification
- `backend/app/services/editorial_fact_rails.py` — narrow announced/available/released contradiction checks
- `backend/app/services/editorial_images.py` — one-shot trusted generated-media receipts
- `backend/app/services/post_style_lint.py` — what still blocks vs what only warns
- `backend/alembic/versions/0027..0034` — instances, supervisor, routes, slots/evidence, approvals,
  images, audited supervisor modes/skill selection and persisted shadow previews

## Rail 1 — same event, not same topic
`event_dedup.check_event()` returns a three-state verdict `clear | duplicate | unknown`. Layers,
most reliable first:

1. `same_source` — a source message already backs a published post (via `post_sources`). Deterministic.
2. `same_url` — same canonical article. `research_sources.canonical_url()` collapses utm-params,
   `/amp/`, `www.`, fragments; meaningful query (article id) is preserved.
3. High-signal entity/topic overlap: не один общий тег, а минимум три совпавших нормализованных
   термина события (`inkling`, `thinking-machines`, `tinker`, etc.).
4. PostgreSQL lexical candidate retrieval по `title + summary` за окно 72 часа.
5. Qdrant/embedding rerank, если он доступен: высокий score даёт duplicate, review-zone score даёт
   `unknown`, а не ложный `clear`.
6. Если смысловые слои недоступны или попали в серую зону → `unknown`; autonomous publish
   **fail-closed** с `blocked_dedup_unavailable`. Деградация никогда не маскируется как `clear`.

**Tags are not a topic filter.** A single broad overlap (`ai`, `google`, `open-source`) must never
decide. `topics` are accepted only as event entities and only when several concrete terms agree; broad
stopwords are ignored. The old `duplicate_topic` failure mode remains structurally excluded.

После duplicate/unknown агент вправе взять другой действительно сильный кандидат либо явно завершить
slot без поста. Рельса не требует «найти хоть что-нибудь» и не выталкивает его в off-topic.

**Every path into the channel checks.** Autonomous `publish_researched_post` hard-blocks; manual
`save_draft` / `publish` / `approve_draft` only warn — the owner is in the loop and is the final say.
(`approve_draft` had no duplicate check at all before.)

## Rail 2 — one post per hourly publication slot

`editorial_runs` держит state server-side; unique `(kind, origin, slot_started_at)` не позволяет
повторному cron tick/tool call открыть второй run в том же UTC-часе.

```
selecting → researching → publish_attempted → published | skipped | closed
```

- `editorial_feed` идемпотентно открывает или возвращает текущий slot и `run_id`; забытый открытый
  run следующего слота становится `abandoned`.
- `publish_researched_post` requires a valid `run_id`; a successful publish closes the run, so the
  next call gets `run_closed`.
- **A rejection does NOT close the run** — the agent may take the next candidate. On 16.07 it walked
  four candidates in one pass; that is ordinary editorial work. Only `MAX_PUBLISH_ATTEMPTS` (5) bounds it.
- `finish_editorial_run` обязательно отличает осознанный skip от crash/abandoned.
- Owner-facing draft path живёт на отдельном `editorial-interactive`; autonomous tool там физически нет.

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

## Rail 3 — real research and evidence from multiple materials

`read_url` stores a bounded text snapshot/hash and returns an opaque `research_ref`; publish accepts
refs, never model-invented URLs. Source normalization rejects Telegram URLs and duplicate domains,
while style validation requires at least two external domains. Each central evidence item contains a
literal `support_quote` present in its receipt, and the evidence ledger must span at least two distinct
receipts. Backend verifies provenance and diversity, not journalistic authority: reliability,
contradictions and whether the material is worth publishing remain the editor's judgment.

## Rail 4 — do not turn an announcement into a completed release

`editorial_fact_rails.validate_release_status()` blocks one deliberately narrow, objective
contradiction: the public text calls an AI model open/open-source while the validated evidence says
its weights are scheduled for later. Product/API availability and publication of weights are
separate facts. The rail asks for one wording rewrite; it does not decide whether the story deserves
a post or assign trust classes to research materials.

## What still blocks vs what only warns
`post_style_lint.validate_autopost` blocks only the objectively broken and source violations:
`non_russian_text`, `broken_unicode` (CJK), `broken_output` (<300 chars — an artefact, not a short
post), `over_telegram_limit`, `telegram_source`, `insufficient_source_domains`.

Length (900/3200), paragraph count and visible scaffolding come back as **warnings**: the agent sees
them and decides. `_REWRITABLE` (→ `next_action=rewrite_once`) is now only what rewriting can fix.

## Gotchas
- **`reread_sources`**: `read_url` receipts live 24h. Stale ones used to surface as
  `insufficient_source_domains` + `stop_without_post`, so the agent dropped a good story instead of
  re-reading the URL — the anti-fabrication rail punished honest behaviour.
- **`autopublish_key` is released on send failure**, otherwise a network blip made a story
  permanently unpublishable ("already published" forever).
- **Post embedding = title + summary** (`TEXT_SCHEMA_VERSION` in `embeddings.py`, carried in
  `indexed_by`): by title alone "Anthropic launches X" and "Anthropic raises a round" are nearly
  identical. Changing the composition bumps the version → automatic reindex through the normal backlog.
- **After rebuilding MCP recreate the matching Hermes service** — gateway caches `tools/list` and
  would hand the agent the old `publish_researched_post` schema without `run_id`.

## Related
- Channel character lives in `hermes/SOUL.editorial.md` + `channel-profile.md` (context for judgement,
  not a topic allowlist); the pass workflow is `hermes/skills/news-autopublisher/SKILL.md`.
- `persona.md` — SOUL is now rolled out from the repository on every start.
- `approval.md` — the manual, owner-in-the-loop path.
