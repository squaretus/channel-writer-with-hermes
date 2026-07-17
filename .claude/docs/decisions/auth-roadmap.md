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
2. **External barrier is the host reverse proxy (nginx), not the app stack.** The deployment
   chain is `tunnel → host nginx (strong auth) → caddy → app`. The host nginx already
   authenticates every external request, so Caddy does NOT add its own barrier: `caddy` only
   reverse-proxies (`/api/*` → backend, `/` → frontend) and binds to `127.0.0.1`. An extra
   `basic_auth` at Caddy was considered and rejected as redundant (double prompt) and risky
   (an unset/`CHANGE_ME` hash fails closed and would take the site down). Do NOT expose Caddy
   externally without an authenticating layer in front.
3. **MCP is profile-authenticated and unpublished:** each physical registry requires its own static
   Bearer credential and its port is never published in Compose. The SSRF risk of `read_url` is
   mitigated independently (see `services/net_guard.py`, `assert_public_url`).
4. **Agent identity on `/llmproxy/*` is authenticated internally:** chat and STT reuse the physical
   instance's MCP Bearer credential and require it to match the model alias. Full user auth and rate
   limiting remain deferred; request parsing still fails with 400/413 before forwarding.

## Future work (user-auth slice)

- Introduce `app/api/deps.py::require_admin` and attach it to the admin router
  (`dependencies=[Depends(require_admin)]`).
- Rotate internal MCP/proxy credentials independently and consider mTLS for cross-host deployments.
- Add rate limiting to `/llmproxy/*`.

## Consequences

- External access control lives entirely at the host nginx (strong auth) in front of Caddy.
  The admin API itself has no user auth; never expose Caddy/`/api` to the internet without that layer.
- The admin surface is not reachable from outside without passing the host proxy, but
  internal MCP and LLM-proxy agent calls are additionally bound to per-profile credentials.
