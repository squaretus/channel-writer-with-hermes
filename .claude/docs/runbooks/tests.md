# Tests

How to run and reason about the test suite (backend pytest + frontend build).

## Steps

1. Backend unit/integration suite (from `backend/`):
   ```bash
   cd backend && .venv/bin/python -m pytest -q
   ```
   Config lives in `pyproject.toml` `[tool.pytest.ini_options]`: `asyncio_mode = "auto"`
   (no `@pytest.mark.asyncio` needed), `pythonpath = "."`, `testpaths = ["tests"]`.
   There is **no `conftest.py`** — fixtures are local to each test file.

2. Run a single file / test:
   ```bash
   cd backend && .venv/bin/python -m pytest tests/test_normalize.py -q
   cd backend && .venv/bin/python -m pytest tests/test_messages.py::test_manual_transitions_never_target_posted -q
   ```

3. Frontend has no test suite; the compile-time gate is the build (from `frontend/`):
   ```bash
   npm run build          # next build
   npm run lint           # next lint (optional)
   ```

## What needs a real service vs. what is pure

<!-- generated, verify -->
As of this suite (58 `test_*.py` files) **no test opens a real Postgres connection** —
the whole backend suite runs with just the venv, no `docker compose up db` required.
The DB layer is exercised through fake sessions, not a live engine.

- **Pure logic, no I/O** — normalize/hashing/ad-filter (`test_normalize.py`), status matrix &
  delete guards (`test_messages.py`, fake session with `get/execute/delete/commit`), period parsing
  (`test_period.py`), LLM adapt/quota/usage extraction (`test_llm_adapt.py`, `test_quota.py`,
  `test_llm_usage.py`), provider roles/positions/types, provider retry selection
  (`test_provider_retry.py` — pure `due_for_retry` + one worker cycle with mocked
  `list_providers`/`check_provider`), RSS normalization (`test_rss.py`),
  post actions/memory/style-lint, SSE generator (`test_sse.py`, injected fakes).
- **Telethon boundary mocked** — `test_listener.py`, `test_accounts.py`, `test_bundle.py`,
  `test_onboarding.py`, `test_normalize.py`. No network to Telegram; the reader/listener are driven
  through fakes/injections (per project rule: Telethon is the only system boundary that gets mocked).
- **HTTP/network mocked** — `test_bot.py` (Bot API), `test_read_url.py` (Cloak/httpx fetch),
  `test_provider_test.py`, `test_llm_models.py`, `test_llm_proxy_routing.py`, `test_llm_usage.py`
  use fake clients / injected transports (e.g. `_FakeClient(exc=RuntimeError("connection refused"))`).
- **Temp SQLite (not Postgres)** — `test_hermes_chat.py`, `test_hermes_cron.py` build a throwaway
  `state.db`/`jobs.json` with `sqlite3.connect` + `tmp_path` to test read-only Hermes state access;
  `test_soul.py`, `test_mcp_media.py`, `test_bot.py` use `tmp_path` for files.

Note: project convention (`.claude/CLAUDE.md` → Тесты) reserves the pattern "DB-эндпоинты — e2e с
реальным Postgres" for endpoint tests; the current suite does not include any such live-DB test, so
Postgres is not a prerequisite today. If a real-Postgres e2e test is added, it will need
`docker compose up -d db` first.

## Common issues

- **`ModuleNotFoundError` / import errors** — run from `backend/` so `pythonpath = "."` resolves
  `app.*`; use the venv interpreter (`.venv/bin/python -m pytest`), not a global pytest.
- **Async test not collected** — should not happen (`asyncio_mode = "auto"`); if it does, confirm you
  invoked pytest via the project venv where `pytest-asyncio` is installed.
- **Frontend build fails on types/lint** — that is the intended gate; there are no `*.test.tsx`.

## Where logs / metrics

- pytest output is stdout only (no CI dashboard configured here).
- Test style reference: `backend/tests/` — Russian docstrings/asserts, fakes only at the Telethon
  (and network/DB) boundary; use skill `test-pytest` before writing new tests.
