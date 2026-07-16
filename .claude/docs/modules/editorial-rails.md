# Editorial rails (autonomous editor boundaries)

## Purpose
Keep the autonomous editor inside safe boundaries **without deciding for it**. The backend enforces
exactly three rails — the same story cannot ship twice, one pass ships at most one post, sources are
real external URLs from two domains. Everything else (topic, angle, depth, structure, length, tone,
and the choice to publish nothing) belongs to the agent.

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
- `backend/app/services/post_style_lint.py` — what still blocks vs what only warns
- `backend/alembic/versions/0026_editorial_runs.py`

## Rail 1 — same event, not same topic
`event_dedup.check_event()` returns a `DedupVerdict {duplicate, reason, matched_post_id,
matched_post_url, similarity}`. Layers, most reliable first:

1. `same_source` — a source message already backs a published post (via `post_sources`). Deterministic.
2. `same_url` — same canonical article. `research_sources.canonical_url()` collapses utm-params,
   `/amp/`, `www.`, fragments; meaningful query (article id) is preserved.
3. `same_event` — embedding of `title + summary` against posts published within
   `event_dedup_window_hours` (72), above `event_dedup_similarity` (0.86).
4. `unavailable` — no embedding provider or Qdrant is down → **fail-open**, publication proceeds and
   the verdict says so out loud. A silent "no duplicates" is more dangerous than a missed duplicate;
   `vector_store.search(strict=True)` exists so an outage stays distinguishable from "nothing matched".

**Tags decide nothing.** `check_event` does not accept `topics` even as a parameter — the old failure
is structurally impossible, not merely discouraged. `topics` remain memory/search metadata.

The threshold is deliberately high: a false duplicate pushes the agent off-topic (see above), which
is worse than an occasional missed one.

**Every path into the channel checks.** Autonomous `publish_researched_post` hard-blocks; manual
`save_draft` / `publish` / `approve_draft` only warn — the owner is in the loop and is the final say.
(`approve_draft` had no duplicate check at all before.)

## Rail 2 — one post per pass
`editorial_runs` holds the state server-side; it used to be a sentence in the skill ("call the tool
once"), which a weak model ignores.

```
selecting → researching → publish_attempted → published | skipped | closed
```

- `editorial_feed` opens a run and returns `run_id`; an open run older than 2h is closed as
  `abandoned` when the next one opens (no separate reaper).
- `publish_researched_post` requires a valid `run_id`; a successful publish closes the run, so the
  next call gets `run_closed`.
- **A rejection does NOT close the run** — the agent may take the next candidate. On 16.07 it walked
  four candidates in one pass; that is ordinary editorial work. Only `MAX_PUBLISH_ATTEMPTS` (5) bounds it.
- Manual tools don't need `run_id`: they live on a different MCP surface (`tgchan`, not
  `tgchan-autopublisher`).

The table doubles as observability: `candidates_shown`, `feed_shape`, `selected_message_ids`,
`rationale` (the agent's own justification — recorded, never a gate), `rejections`, `outcome`.

## Affordance — a wide, honest feed
`editorial_feed` is **not** a filter. Hacker News supplied 763 of ~1500 pending items and took ~60%
of a 12-item window ("British Steel taken into public ownership", "SpaceX stock slides"); the
AI-native channels drowned. `editorial_feed.diversify()` round-robins by `channel_key` so every
source gets a voice (`max_per_source`, relaxed when material is thin), and `feed_shape` reports the
skew **to the agent** instead of hiding it. No scoring, no topical selection, no drop.

Sources stay subscribed. Skew is a representation problem, not a subscription problem — do not
"fix" it by disabling feeds.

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
- **After rebuilding `mcp` run `docker compose restart hermes`** — the gateway caches `tools/list` and
  would hand the agent the old `publish_researched_post` schema without `run_id`.

## Related
- Channel character lives in `hermes/SOUL.md` (context for judgement, not a topic allowlist);
  the pass workflow is `hermes/skills/news-autopublisher/SKILL.md`.
- `persona.md` — SOUL is now rolled out from the repository on every start.
- `approval.md` — the manual, owner-in-the-loop path.
