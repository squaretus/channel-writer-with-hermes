# Tests

There is **no automated test suite** in this project (owner decision, 16.07.2026): `backend/tests/`
was deleted and `pytest` was removed from dependencies. TDD and the global "tests are mandatory"
rule do not apply here. Verification = code review + live run.

## Steps

1. Backend has **no test suite**. <!-- removed: backend/tests/, pytest config in pyproject.toml -->
   The former `cd backend && .venv/bin/python -m pytest -q` flow no longer exists —
   no `tests/` directory, no `[tool.pytest.ini_options]`, no `pytest`/`pytest-asyncio` installed.
   Verify backend changes by running the affected process and reviewing behavior:
   ```bash
   cd backend && .venv/bin/alembic upgrade head          # migrations apply
   cd backend && .venv/bin/uvicorn app.main:app --reload  # API :8000, exercise endpoints
   cd backend && .venv/bin/python listener_main.py        # listener process
   ```

2. Frontend has no test suite either; the compile-time gate is the build (from `frontend/`):
   ```bash
   npm run build          # next build
   npm run lint           # next lint (optional)
   ```

## Common issues

- **Frontend build fails on types/lint** — that is the intended gate; there are no `*.test.tsx`.
- **Tempted to add pytest / a test file** — don't. Per project convention tests are not written
  here; the `test-pytest` and `superpowers:test-driven-development` skills are disabled for this repo.

## Where logs / metrics

- No CI test dashboard configured; verification is manual (review + live run).
