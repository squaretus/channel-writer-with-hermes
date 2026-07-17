"""Profile-driven MCP server (HTTP / streamable-http)."""
from __future__ import annotations

import os

from app.mcp import MCP_PROFILE, load_profile, mcp
from app.mcp.registry import validate_server_token

from app.mcp.helpers import _channel_post_url, _media_path, _newest_image  # noqa: F401

if __name__ == "__main__":
    if MCP_PROFILE == "admin-read":
        raise SystemExit("admin-read profile cannot run as an MCP server")
    validate_server_token(os.getenv("MCP_BEARER_TOKEN", ""))
    load_profile()
    mcp.run(transport="streamable-http")
