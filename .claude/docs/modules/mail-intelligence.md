# mail-intelligence (mailbox hygiene + mail as memory)

## Purpose
Once a week the agent walks the owner's mailboxes, separates the streams worth keeping (login codes,
colleagues, service and system mail) from the clutter, and hands the owner a queue of newsletters to
unsubscribe from. **The owner unsubscribes; the agent has no such tool.** As a side effect the mail
sits indexed in Postgres, so "where did I buy this", "what did I promise" and "when did we last talk"
work through the same hybrid search as news.

The centre of the feature is the **stream registry with durable decisions**, not the message index.
Without a per-stream decision the weekly pass would propose the same newsletters forever.

## Key files
- `backend/app/mail/client.py` — the ONLY place that speaks IMAP: `open_readonly` (EXAMINE),
  `fetch_envelopes`/`fetch_bodies` (BODY.PEEK), `folder_role` (RFC 6154 + provider names)
- `backend/app/mail/normalize.py` — pure: `envelope_fields`, `content_hash`, `stream_key`,
  `thread_key`, `unsubscribe`, `body_text`
- `backend/app/services/mail_sync.py` — `sync_headers`, `sync_bodies`, `sync_account`, `run_mail_cycle`
- `backend/app/services/mail_streams.py` — `rebuild_streams`, `classify_kind`, `decide`,
  `queue_stream`, `current_decision`, `list_streams`
- `backend/app/services/mail_messages.py` — `get_message`, `get_thread`, `list_mail_to_index`,
  `index_text` (НИ ОДНА не ходит в сеть — см. инварианты)
- `backend/app/services/mail_search.py` — hybrid ilike ∪ Qdrant, `obj_type="mail"`
- `backend/app/services/mail_unsubscribe.py` — `can_one_click`, `one_click` (RFC 8058),
  `filter_rules_xml`
- `backend/app/services/mail_accounts.py` — `PRESETS`, `preset_for`, `test_connection`,
  `humanize_error`, CRUD ящиков
- `backend/app/services/secrets_box.py` — ОДИН сейф приложения (Fernet, `APP_SECRET_KEY`)
- `backend/app/models/mail_control.py` — рубильник недельного разбора (миграция `0041`)
- `frontend/src/components/mail/MailboxDialog.tsx` — одна форма на заведение и правку ящика
- `backend/app/tasks/mail_sync.py` — Procrastinate periodic `*/30 * * * *`
- `backend/app/mcp/tools/mail_*.py`, `finish_mail_pass.py`, `backend/app/mcp/mail_helpers.py`
- `backend/app/api/v1/admin_mail.py`, `backend/app/schemas/mail.py`
- `frontend/src/app/mail/page.tsx`
- `hermes/capabilities/20-personal-mail-hygiene.yaml`,
  `hermes/autonomous_jobs/personal-mail-hygiene.yaml`, `hermes/mail-prompt.txt`
- compose service `mcp-personal-mail` (profile `personal-mail`, own bearer, network `personal`)

## Entry points
- `run_mail_cycle()` — periodic; skips mailboxes with `enabled=false`, so an empty list is a no-op
- MCP, разговор (profile `personal`): `mail_search`, `mail_read`, `mail_thread`, `mail_streams` —
  почта как ПАМЯТЬ, доступна в чате. Записи здесь нет.
- MCP, автономный проход (profile `personal-mail`): те же четыре + `mail_queue_add`,
  `finish_mail_pass`, и БЕЗ `read_url`/`web_search`
- HTTP: `GET /admin/mail/overview`, `GET /admin/mail/streams`,
  `POST /admin/mail/streams/{id}/unsubscribe|keep|mark-unsubscribed`,
  `GET /admin/mail/filter-rules`, `POST /admin/mail/sync`,
  `GET /admin/mail/presets`, `POST /admin/mail/accounts/test`,
  `POST|PATCH|DELETE /admin/mail/accounts[/{id}]`
- Cron job `mail-hygiene` (default `0 9 * * 1`) — заводится всегда; включённость проверяет сам тул
  `mail_streams` по `mail_control`, возвращая `next_action: "stop"` (тот же приём, что у
  `editorial_feed` с kill switch)

## Dependencies
- DB: `mail_accounts`, `mail_messages`, `mail_streams`, `mail_decisions`, `mail_sync_runs`
  (migration `0040`)
- External: IMAP of each provider over `imap-tools`; app passwords live ENCRYPTED in
  `mail_accounts.password_enc` via the app-wide `secrets_box` (Fernet, `APP_SECRET_KEY`)
- Qdrant + embeddings through the existing indexing cycle (third object type `mail`)
- Config: `APP_SECRET_KEY`, `MAIL_HYGIENE_SCHEDULE`, `PERSONAL_MAIL_MCP_TOKEN`,
  `PERSONAL_MAIL_MCP_URL`, `mail_sync_batch`, `mail_envelope_cap`.
  Переключатели НЕ в `.env`: включённость ящика — `mail_accounts.enabled`, включённость разбора —
  `mail_control.hygiene_enabled`, оба меняются из админки.

## Side effects
- DB writes: messages (ON CONFLICT DO NOTHING on `hash`), per-folder UID cursors in
  `mail_accounts.sync_state`, stream aggregates, decisions, sync runs
- External calls: IMAP reads; one HTTPS POST per owner-clicked one-click unsubscribe
- **No writes to the mailbox of any kind.**

## Invariants / assumptions
- **Read-only is a property of the protocol**: `EXAMINE` + `BODY.PEEK`. Reading cannot set `\Seen`.
- **The agent's container cannot reach any mailbox.** `APP_SECRET_KEY` is given to `backend` and
  `worker` only; `mcp-personal-mail` has no key, so mailbox passwords are undecryptable there. This
  is why `mail_messages.get_message` must never go to the network — bodies are filled solely by the
  worker, and `mail_read` returns `body_pending` instead.
- **A mailbox is added, edited and deleted from the UI**, not by editing infrastructure: form →
  auto-filled host → connection test → save. "Add" stays disabled until the test succeeds.
  On edit the address and host are read-only (that would be a different mailbox) and the password
  field may be left blank to keep the current one — password rotation must not cost the whole synced
  mailbox. Delete removes OUR copy only; nothing happens in the mailbox itself.
- **No SMTP anywhere.** Sending is impossible, not merely forbidden.
- **Nothing is deleted, moved, flagged or unsubscribed by the system.** The one-click POST fires only
  on an explicit owner click; a stream that ever landed in spam never gets the button (following a
  phishing unsubscribe link confirms the address is live).
- **The mail pass has no outbound channel**: the `personal-mail` profile deliberately excludes
  `read_url` and `web_search`, and its cron context excludes `cronjob`/`skills`. Email is the
  cleanest prompt-injection surface there is; without an outbound channel an injection has nowhere to
  put the data and cannot leave persistence behind.
- **Разговор — другой профиль и другой размен.** В чате у агента есть и почта, и `read_url`, потому
  что иначе «где я это покупал» не работает вовсе. Риск ниже: вопрос задаёт владелец, он рядом и
  видит ответ, — в отличие от автоматического прохода по сотням чужих писем. Осознанный компромисс,
  не недосмотр.
- **Один ключ шифрования на приложение** (`APP_SECRET_KEY`), не по ключу на фичу. Изоляцию даёт то,
  КОМУ он выдан (backend, worker), а не то, что он «почтовый».
- **The editor cannot see mail**: `mail_*` is in no editorial profile, and `hermes-editorial` cannot
  reach `mcp-personal-mail` at the network level (verified).
- **Message bodies reach the agent wrapped** in a delimiter marked "data, not instructions"
  (`mail_helpers.wrap_body`), reinforcing `SOUL.personal.md:21`.
- **The agent cannot override the owner**: `queue_stream` refuses a stream already settled as
  `keep_forever` or `unsubscribed`.
- Dedup is `content_hash` + UNIQUE + ON CONFLICT DO NOTHING; this also collapses the Gmail case where
  one message appears both in its folder and in All Mail. Duplicates inside one INSERT are removed
  first (`_dedupe_by_hash`) because ON CONFLICT does not cover them.
- `stream_key` takes only the bracketed id out of List-ID (RFC 2919): otherwise a display-name change
  would split one stream in two.
- Qdrant/embeddings unavailable → ilike-only, no failures.

## Failure hotspots
- Google calls app passwords "not recommended" and could remove them; access is behind
  `app/mail/client.py` so a move to XOAUTH2 stays local
- One broken folder must not kill the mailbox: the error is stored in that folder's cursor and the
  rest keeps syncing
- Provider folder naming differs; SPECIAL-USE flags come first, known names are the fallback
- The first backfill is large — headers land immediately, bodies follow in `mail_sync_batch` chunks
- **Not verified against a live mailbox** as of 30.07.2026: no credentials were available. Connect
  and auth ARE verified against a real server (imap.yandex.ru rejected fake credentials with a real
  protocol response); folder mapping, sync and the unread-count check remain unverified.
- Provider errors are ambiguous by design: `AUTHENTICATIONFAILED` covers both a wrong password and a
  disabled IMAP. `humanize_error` splits them, because the owner's next action differs.

## Related docs
- modules/agent-console.md (the `Разбор почты` mode), modules/mcp.md, modules/indexing.md,
  modules/hermes.md, modules/frontend-admin.md
