# Database migrations (Alembic, async)

Alembic manages the PostgreSQL schema for `backend/`. Migrations are async (SQLAlchemy 2 + asyncpg),
numbered `0001..NNNN`, linear chain. Current head: `0020` (provider category + model cache); previous `0019` (soul_versions).

## Steps

### Local (from `backend/`)
```bash
.venv/bin/alembic upgrade head        # apply all pending
.venv/bin/alembic downgrade -1        # roll back one revision
.venv/bin/alembic current             # show applied head
.venv/bin/alembic history             # show chain
```
Requires a reachable Postgres. DB URL is NOT in `alembic.ini` — `alembic/env.py` pulls it from
`app.config.settings.database_url` (`.env`). To run migrations natively against the Docker Postgres:
`docker compose up -d db` first.

### Docker (as on server)
The `backend` service applies migrations automatically on boot — its compose command is
`sh -c "alembic upgrade head && uvicorn ..."`. So `docker compose up -d --build` migrates on startup.
Manual run inside the running container:
```bash
docker compose exec backend alembic upgrade head
docker compose exec backend alembic current
```
(Single compose file `compose.yaml`, no override; env via `env_file: .env`.)

## Creating a new revision
1. Add/modify the model in `backend/app/models/` (models are imported in `env.py` via `from app import models`,
   which registers them in `Base.metadata`).
2. Create the migration file `backend/alembic/versions/00NN_<slug>.py`. Convention in this repo:
   revision id is the zero-padded number as a **string** (`revision = "0019"`, `down_revision = "0018"`),
   hand-written `upgrade()`/`downgrade()` with a short module docstring explaining WHY. Autogenerate is not
   the norm here — migrations are written by hand and kept small.
3. Chain `down_revision` to the current head; keep the sequence linear (no branches — `branch_labels = None`).

## UUIDv7 primary keys
- All PK/FK are UUIDv7 generated **app-side** via `uuid6.uuid7` (`from uuid6 import uuid7`). Postgres 16 has no
  native `uuidv7()`, so there is NO server-side default — columns are declared
  `sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True)` with no `server_default`.
- ORM models set `default=uuid7` on the mapped column, so ORM inserts fill the id.
- **Core inserts bypass the ORM default** → id must be passed explicitly. See `services/messages.py`
  (`insert(...).values(id=uuid7(), ...)` with `ON CONFLICT DO NOTHING`) and `services/posts.py`,
  `services/soul.py`. When writing a Core insert in a new migration/service, always pass `id=uuid7()`.

## Applying on prod (order)
1. `git pull` on the server.
2. `docker compose up -d --build backend` — new `backend` image runs `alembic upgrade head` before uvicorn.
   `listener`, `mcp`, `hermes` share the same backend image but do NOT run migrations; they depend on
   `backend: service_started`, so bring `backend` up first (or rely on `depends_on`).
3. Verify: `docker compose exec backend alembic current` shows the expected head; check `docker compose logs backend`.

## Common issues
- <!-- generated, verify --> Migration hangs / lock: another `backend` boot is mid-`upgrade head`. Only one
  process should migrate at a time; avoid running manual `alembic upgrade` while the service is (re)starting.
- Wrong/missing DB URL: env comes from `.env` (not `alembic.ini`); a missing `.env` or unreachable `db` fails at
  connect, not at Alembic parse time.
- Downgrade of destructive migrations (e.g. `0011_drop_analyzed_status`, `0012_post_sources` which dropped
  `posts.message_id`) may not fully restore data — treat downgrades as schema-only.

## Where logs / metrics
- `docker compose logs backend` (migration output at container start).
- `alembic/versions/` — full history; head tracked in `alembic_version` table.

## Related docs
- modules/backend-api.md
- decisions/uuidv7-primary-keys.md
