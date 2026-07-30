# agent-console (agent-centric admin + tool grants)

## Purpose
The agent is the primary entity of the admin UI. One screen per agent holds persona, tools, skills
and schedule; the word "profile" never reaches the owner. On top of that, the owner can switch
individual MCP tools off per mode from the same screen.

Before this module the agent was already the de-facto axis — `/soul`, `/skills`, `/cron` and `/chat`
all took an `instance` query param — but the UI was organised by artifact type, so the owner had to
re-pick the agent on four screens.

## Key files
- `backend/app/models/agent_tool_grant.py` — `agent_tool_grants` (migration `0039`),
  UNIQUE `(profile, tool)`; a row exists ONLY when the owner changed something
- `backend/app/services/tool_grants.py` — `MODE_LABELS`, `modes_for_agent`, `ceiling`,
  `disabled_tools`, `set_grant`, `GrantError`
- `backend/app/mcp/grants_runtime.py` — in-process cache (TTL 10s), `is_disabled`,
  `install_list_filter`
- `backend/app/mcp/registry.py` — the `@tool` wrapper checks the grant BEFORE `_record_usage`
- `backend/app/api/v1/admin_agents.py` — `GET /admin/agents`, `GET|PUT /admin/agents/{key}/tools`
- `backend/app/schemas/agent.py` — `AgentModeOut`, `AgentToolOut`, `AgentToolUpdate`
- `frontend/src/app/agents/page.tsx`, `frontend/src/app/agents/[key]/page.tsx`
- `frontend/src/components/agents/AgentPersonaTab.tsx`, `AgentToolsTab.tsx`, `AgentSkillsTab.tsx`,
  `AgentCronTab.tsx`

## Entry points
- `GET /admin/agents` → `[{key, label, modes: [{profile, label}]}]`
- `GET /admin/agents/{key}/tools?mode=<profile>` → tools of that mode with `enabled`/`reason`
- `PUT /admin/agents/{key}/tools/{tool}?mode=<profile>` body `{enabled, reason}` → 422 outside ceiling
- UI: `/agents`, `/agents/[key]?tab=persona|tools|skills|cron`; `/soul` and `/skills` are redirects

## Modes (internal profile → what the owner sees)
| Profile | Agent | Mode |
|---|---|---|
| `personal` | Личный Hermes | Разговор |
| `personal-mail` | Личный Hermes | Разбор почты |
| `editorial-interactive` | Редактор канала | Разговор |
| `editorial-cron` | Редактор канала | Автономный проход |

The mode axis is not decorative. `editorial-cron` holds `publish_researched_post` and NOT
`edit_post`; `editorial-interactive` is the reverse. The editor can publish only during its
autonomous hourly pass, never while chatting — collapsing the axis would lose that.

## Dependencies
- DB: `agent_tool_grants` (0039), `mcp_tool_usage` (0010)
- `app/mcp/profiles.py` — the ceiling; `app/services/agents.py::agent_for_mcp_profile`
- Existing admin APIs reused as tabs: `admin_soul.py`, `admin_skills.py`, `admin_cron.py`

## Side effects
- DB writes: one upsert per toggle
- MCP processes read grants on every tool call (cached 10s)

## Invariants / assumptions
- **Grants can only NARROW.** `profiles.py` is the sole source of truth for what a mode may ever
  hold; `set_grant` raises `GrantError` → 422 for a tool outside the ceiling. Without this the admin
  screen itself would be a privilege-escalation surface.
- Enforcement lives on the CALL path, not only in `tools/list`: Hermes caches the listing and will
  invoke a tool that already vanished from it.
- `modes_for_agent` returns only modes whose profile exists in code — the hand-maintained label map
  may run ahead of `profiles.py` and must not 500 the endpoint.
- `install_list_filter` reads only the cache snapshot: `list_tools` is sync and runs inside the event
  loop, so it cannot hit the DB. A freshly started process shows an unfiltered list until the first
  tool call; acceptable, because the call check is the real boundary.
- Capability YAMLs are NOT rewritten on toggle, so `capabilities.revision` stays stable and
  `runtime_check.py` keeps passing. The client `include` naming a hidden tool is harmless.

## Failure hotspots
- `mcp._tool_manager` is private FastMCP API, used here and in `api/v1/admin_mcp.py` — check both on
  package upgrade
- A toggle is invisible to a live Hermes session until it re-lists; the UI says so under the switch
- Grants cache holds the last snapshot when the DB is unreachable: never widens access, but a
  re-enable can lag

## Related docs
- modules/mcp.md (profiles and the tool registry), modules/persona.md (SOUL tab),
  modules/mail-intelligence.md (the `personal-mail` mode), modules/frontend-admin.md
