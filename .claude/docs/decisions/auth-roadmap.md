# ADR: Authentication roadmap (admin API & MCP)

## Status

Accepted (interim). Full user authentication deferred to a dedicated future slice.

## Context

Slice 1 shipped the admin API (`/api/v1/admin/*`), the LLM proxy (`/llmproxy/*`) and the
MCP server (`:9000`) with **no authentication**. The only access control was port binding
to `127.0.0.1` plus an assumed host-level nginx. A security review found this boundary is
thinner than assumed:

- `GET /api/v1/admin/agent-config` returned raw provider API keys and was proxied to the
  outside by Caddy `/api/*`. (Fixed separately: the endpoint was removed — it had no live
  consumer; the only caller, `hermes/sync-model.sh`, was dead code.)
- Every other admin route (delete accounts/posts/messages, edit persona SOUL.md, reconfigure
  LLM providers) is reachable without credentials.
- The MCP server (`FastMCP(host=0.0.0.0, port=9000)`) exposes `publish`, `edit_soul`,
  `delete_post`, `read_url` to any container on the compose network.

## Decision

1. **Full auth (user login, sessions/tokens, per-route `require_admin` dependency) is a
   separate future slice.** We do not add route-level guards now.
2. **Interim barrier at the edge:** Caddy enforces site-wide HTTP Basic auth (both `/` and
   `/api/*`) via `basic_auth` using `CADDY_ADMIN_USER` / `CADDY_ADMIN_PASSWORD_HASH` from
   `.env`. This closes external access to the whole admin surface until real auth lands.
   Since the UI itself has no login, a single shared admin credential at the edge is the
   coherent interim.
3. **MCP stays unauthenticated but unpublished:** its port is never published in
   `compose.yaml`; only same-network containers reach it. MCP-level auth will arrive with
   the user-auth slice. The SSRF risk of `read_url` is mitigated independently (see
   `services/net_guard.py`, `assert_public_url`).
4. **Rate limiting** on `/llmproxy/*` is deferred to the same slice; only request-parsing
   robustness (400 on bad JSON, 413 on oversized body) ships now.

## Future work (user-auth slice)

- Introduce `app/api/deps.py::require_admin` and attach it to the admin router
  (`dependencies=[Depends(require_admin)]`).
- Add MCP bearer-token auth (shared secret known to Hermes) or mTLS on the compose network.
- Replace the Caddy Basic-auth barrier with the real login flow.
- Add rate limiting to `/llmproxy/*`.

## Consequences

- Operators MUST set `CADDY_ADMIN_USER` and a valid bcrypt `CADDY_ADMIN_PASSWORD_HASH`
  before exposing the stack; an unset/invalid hash fails closed (Caddy rejects requests).
- The admin surface is no longer reachable from outside without the shared credential, but
  inside the compose network there is still no per-service auth (accepted for Slice 1/2).
