# Approval (draft-based post approval)

## Purpose
Owner approves posts via chat instead of auto-posting. The pipeline never publishes on its own:
the agent saves a **draft** (`posts.status='draft'`), the platform sends a preview to the owner's DM,
and only an explicit `approve_draft` publishes the saved text to the channel. This module is the set
of MCP tools + shared helpers that manage the draft lifecycle.

## Key files
- `backend/app/mcp/tools/save_draft.py`
- `backend/app/mcp/tools/get_latest_draft.py`
- `backend/app/mcp/tools/edit_draft.py`
- `backend/app/mcp/tools/approve_draft.py`
- `backend/app/mcp/tools/reject_draft.py`
- `backend/app/mcp/tools/delete_draft.py`
- `backend/app/mcp/helpers.py` (`_notify_owner_draft`, `_existing_message_ids`, `_parse_source_ids`, `_resolve_media_path`, `_source_urls`, `_resolve_draft`, `_send_to_channel`)
- `backend/app/services/posts.py` (`create_post`, `find_recent_duplicate_draft`, `recent_drafts`, `overlapping_recent_post`, `latest_draft`, `draft_media_path`, `post_source_ids`)
- `backend/app/services/post_actions.py` (shared admin/MCP post edit + delete logic)

## Entry points
- `save_draft(text, source_message_id?, media_path?, source_message_ids?, summary?, topics?) → dict` — MCP tool, category «Черновики/одобрение». Idempotent.
- `get_latest_draft() → dict` — latest `draft` with text/media/sources.
- `edit_draft(text, draft_id?) → dict` — replace draft text, re-notify owner.
- `approve_draft(draft_id?) → dict` — publish saved text to channel, mark sources `posted`.
- `reject_draft(draft_id?) → dict` — draft + all source messages → `rejected`.
- `delete_draft(draft_id?) → dict` — erase draft row (sources stay `pending`).

All `draft_id`-taking tools default to the latest draft when omitted (`_resolve_draft`).

## Dependencies
- DB: `posts` (status='draft'), `post_sources` (join to source news), `messages` (source status transitions)
- Service: `app.telegram.bot` (send/edit/delete via Bot API — the only network boundary)
- Service: `app.services.posts`, `app.services.messages`, `app.services.post_style_lint` (`lint_post_text`)
- Config: `settings.tg_bot_token`, `tg_target_channel` (public channel), `tg_home_channel` (owner DM)
- Normalize: `app.telegram.normalize.strip_for_channel` (drops CTA tail + «Источник» line)

## Side effects
<!-- generated, verify -->
- DB writes: inserts into `posts` + `post_sources` (`create_post`); status updates on `posts` and `messages`.
- External calls (Bot API): `_notify_owner_draft` sends **exactly two** messages to owner DM on save/edit
  (header «Предложение нового поста»/«Черновик обновлён» + rendered post with sources appended to the same body message).
  `approve_draft` posts to the public channel via `_send_to_channel` → `bot.send_post`.
- No async jobs enqueued (pipeline runs are Hermes cron sessions, external to this module).
- The model must NOT reprint the post after save/edit — the platform sends the preview (reprints
  inflated context to ~22k tokens and broke Cyrillic/emoji).

## Invariants / assumptions
<!-- generated, verify -->
- A draft stores **exactly the channel text** (`strip_for_channel` applied in save/edit) — no CTA, no «Источник» line.
  Sources live in `post_sources`; owner sees them only via the notify message.
- `save_draft` is **idempotent** within a 30-min window (`find_recent_duplicate_draft`): same source set
  (set-equal) OR same normalized text → returns the existing draft with `duplicate=True`, does not create a
  second draft or send a second preview. Guards a weak model calling `save_draft` twice in one run
  (bug 11.07.2026 «как будто два процесса Гермеса»).
- `_existing_message_ids` filters out non-existent source ids BEFORE insert — an FK on a garbage id would
  roll back the whole draft row (regression source on the publish path, 09.07).
- Only the system sets `posted` (via `approve_draft`/publish); manual `posted` is forbidden elsewhere.
- `reject_draft` propagates `rejected` to all source messages; `delete_draft` leaves them `pending`
  (topic can be picked again). This is the deliberate difference between the two.
- `approve_draft` publishes the **saved** draft text as-is; the agent passes nothing to reprint.
- Image is not lost: `save_draft`/`approve_draft` auto-resolve `media_path` from the first source news
  that has one (`_resolve_media_path`) when the agent omits the argument.

## Failure hotspots
<!-- generated, verify -->
- Owner notification is best-effort: if DM token/channel unset or send fails, `owner_notified=false` and
  the model is expected to show the post itself. Draft is already saved regardless.
- `approve_draft` publishes to channel BEFORE committing DB status changes; a channel-send failure returns
  `ok=false` and leaves the draft untouched (safe), but a DB failure after a successful send would leave a
  channel post without an updated draft row (mitigated on the publish tool, verify parity here).
- `find_recent_duplicate_draft` compares normalized text and source sets only within `recent_drafts`
  (30 min / 25 rows) — a slow double-call outside the window would still duplicate.
- HTML render of the preview can fail → `_notify_owner_draft` falls back to plain text (`parse_mode=None`).

## Related docs
- modules/mcp.md (tool registry + `@tool` usage tracking)
- modules/persona.md (SOUL drives the approval dialogue)
- modules/hermes.md (cron pipeline that calls these tools)
- modules/backend-api.md (admin post edit/delete shares `services/post_actions.py`)

## Workspace approvals

This is separate from draft approval. Dangerous sandbox actions (`workspace_write` overwrite,
`workspace_delete`, arbitrary `workspace_exec`) still require an exact one-shot token bound to
operation + payload hash. The owner decision path is now chat-first:

1. workspace tool returns `approval_required`;
2. agent calls `request_workspace_approval(operation, approval_payload, summary)`;
3. tool creates/reuses a `workspace_approvals` row and returns `clarify.question/choices`;
4. agent calls Hermes `clarify`, which Telegram renders as inline buttons;
5. agent records the button result through `decide_workspace_approval`;
6. if approved, `get_workspace_approval` returns the one-shot token and the agent retries the exact
   original action once.

The `/approvals` admin screen remains a fallback/audit surface, not the primary UX. Backend does not
own a Telegram webhook for these buttons, because Hermes already owns the interactive bot gateway.
