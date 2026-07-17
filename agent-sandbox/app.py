"""Non-root MCP control plane for a bounded persistent personal workspace."""

from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import os
import secrets
import shutil
from pathlib import Path
from typing import Any

from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP

from approval import ApprovalLedger, payload_hash, verify_approval
from sandbox_core import command_policy, resolve_workspace_path, workspace_size


WORKSPACE = Path(os.getenv("SANDBOX_WORKSPACE", "/workspace"))
STATE_DIR = Path(os.getenv("SANDBOX_STATE_DIR", "/var/lib/sandbox"))
SOCKET_PATH = Path(os.getenv("SANDBOX_RUNNER_SOCKET", "/run/sandbox/runner.sock"))
BEARER_TOKEN = os.getenv("SANDBOX_MCP_TOKEN", "")
APPROVAL_SECRET = os.getenv("SANDBOX_APPROVAL_SECRET", "")
DISK_QUOTA = int(os.getenv("SANDBOX_DISK_QUOTA_BYTES", str(256 * 1024 * 1024)))
MAX_FILE_BYTES = int(os.getenv("SANDBOX_MAX_FILE_BYTES", str(1024 * 1024)))
MAX_OUTPUT = 64 * 1024
WORKSPACE_GID = int(os.getenv("SANDBOX_WORKSPACE_GID", "20000"))
os.umask(0o007)


def _validate_secrets() -> None:
    if len(BEARER_TOKEN) < 20 or BEARER_TOKEN.upper().startswith("CHANGE_ME"):
        raise ValueError("SANDBOX_MCP_TOKEN must be a non-placeholder value of at least 20 chars")
    if len(APPROVAL_SECRET) < 32 or APPROVAL_SECRET.upper().startswith("CHANGE_ME"):
        raise ValueError("SANDBOX_APPROVAL_SECRET must be a non-placeholder value of at least 32 chars")


class StaticTokenVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        if not secrets.compare_digest(token, BEARER_TOKEN):
            return None
        return AccessToken(token=token, client_id="hermes-personal-sandbox", scopes=["mcp"])


_validate_secrets()
mcp = FastMCP(
    "hermes-personal-workspace",
    host="0.0.0.0",
    port=9000,
    stateless_http=True,
    json_response=True,
    token_verifier=StaticTokenVerifier(),
    auth=AuthSettings(
        issuer_url="http://agent-sandbox:9000",
        resource_server_url="http://agent-sandbox:9000",
        required_scopes=["mcp"],
    ),
)
ledger = ApprovalLedger(STATE_DIR / "consumed.sqlite3")


def _approval_payload(operation: str, payload: dict, reason: str) -> dict:
    return {
        "ok": False,
        "approval_required": True,
        "operation": operation,
        "approval_payload": payload,
        "payload_hash": payload_hash(payload),
        "reason": reason,
        "next_action": "request_workspace_approval",
    }


def _authorize(token: str, operation: str, payload: dict) -> None:
    claims = verify_approval(
        token, operation=operation, payload=payload, secret=APPROVAL_SECRET
    )
    ledger.consume(str(claims["jti"]))


def _prepare_parent(parent: Path) -> None:
    parent.mkdir(parents=True, exist_ok=True)
    relative = parent.relative_to(WORKSPACE)
    current = WORKSPACE
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("symlink traversal is forbidden")
        os.chown(current, -1, WORKSPACE_GID)
        os.chmod(current, 0o2770)


@mcp.tool()
async def workspace_list(path: str = ".", limit: int = 200) -> dict:
    """List workspace entries without following symlinks."""
    try:
        target = resolve_workspace_path(WORKSPACE, path, allow_root=True)
        if not target.is_dir():
            return {"ok": False, "error": "path is not a directory"}
        entries = []
        for item in sorted(target.iterdir(), key=lambda value: value.name)[: max(1, min(limit, 500))]:
            kind = "symlink" if item.is_symlink() else "dir" if item.is_dir() else "file"
            entries.append(
                {
                    "name": item.name,
                    "path": str(item.relative_to(WORKSPACE)),
                    "kind": kind,
                    "size": item.stat(follow_symlinks=False).st_size if kind == "file" else None,
                }
            )
        return {"ok": True, "path": path, "entries": entries, "workspace_bytes": workspace_size(WORKSPACE)}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool()
async def workspace_read(path: str, max_chars: int = 100_000) -> dict:
    """Read one bounded UTF-8 text file from workspace."""
    try:
        target = resolve_workspace_path(WORKSPACE, path)
        if not target.is_file() or target.is_symlink():
            return {"ok": False, "error": "path is not a regular file"}
        size = target.stat().st_size
        if size > MAX_FILE_BYTES:
            return {"ok": False, "error": "file exceeds read limit", "size": size}
        raw = target.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        limit = max(1, min(max_chars, 200_000))
        return {
            "ok": True,
            "path": path,
            "text": text[:limit],
            "truncated": len(text) > limit,
            "size": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool()
async def workspace_search(query: str, path: str = ".", limit: int = 50) -> dict:
    """Search bounded text files in workspace; symlinks and binary files are skipped."""
    if not query or len(query) > 500:
        return {"ok": False, "error": "query must contain 1..500 characters"}
    try:
        root = resolve_workspace_path(WORKSPACE, path, allow_root=True)
        if not root.is_dir():
            return {"ok": False, "error": "path is not a directory"}
        matches = []
        for directory, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [name for name in dirs if not (Path(directory) / name).is_symlink()]
            for name in files:
                file_path = Path(directory) / name
                if file_path.is_symlink() or file_path.stat().st_size > MAX_FILE_BYTES:
                    continue
                raw = file_path.read_bytes()
                if b"\x00" in raw[:4096]:
                    continue
                for number, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
                    if query.casefold() in line.casefold():
                        matches.append(
                            {
                                "path": str(file_path.relative_to(WORKSPACE)),
                                "line": number,
                                "text": line[:500],
                            }
                        )
                        if len(matches) >= max(1, min(limit, 200)):
                            return {"ok": True, "matches": matches, "truncated": True}
        return {"ok": True, "matches": matches, "truncated": False}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool()
async def workspace_write(
    path: str, content: str, overwrite: bool = False, approval_token: str = ""
) -> dict:
    """Create a text file; overwriting an existing file needs an exact one-shot owner approval."""
    encoded = content.encode("utf-8")
    if len(encoded) > MAX_FILE_BYTES:
        return {"ok": False, "error": "content exceeds file limit"}
    try:
        target = resolve_workspace_path(WORKSPACE, path)
        exists = target.exists()
        if exists and (not target.is_file() or target.is_symlink()):
            return {"ok": False, "error": "existing path is not a regular file"}
        if exists:
            payload = {
                "path": path,
                "content_sha256": hashlib.sha256(encoded).hexdigest(),
                "overwrite": True,
            }
            if not overwrite or not approval_token:
                return _approval_payload("workspace_write", payload, "overwriting an existing file")
            _authorize(approval_token, "workspace_write", payload)
        previous = target.stat().st_size if exists else 0
        if workspace_size(WORKSPACE) - previous + len(encoded) > DISK_QUOTA:
            return {"ok": False, "error": "workspace disk quota would be exceeded"}
        _prepare_parent(target.parent)
        resolve_workspace_path(WORKSPACE, str(target.parent.relative_to(WORKSPACE)), allow_root=True)
        if exists:
            temporary = target.with_name(f".{target.name}.{secrets.token_hex(8)}.tmp")
            temporary.write_bytes(encoded)
            os.replace(temporary, target)
        else:
            with target.open("xb") as handle:
                handle.write(encoded)
        os.chown(target, -1, WORKSPACE_GID)
        os.chmod(target, 0o660)
        return {
            "ok": True,
            "path": path,
            "size": len(encoded),
            "sha256": hashlib.sha256(encoded).hexdigest(),
            "created": not exists,
        }
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool()
async def workspace_delete(path: str, recursive: bool = False, approval_token: str = "") -> dict:
    """Delete one workspace path only after exact one-shot owner approval."""
    payload = {"path": path, "recursive": bool(recursive)}
    if not approval_token:
        return _approval_payload("workspace_delete", payload, "deletion is destructive")
    try:
        _authorize(approval_token, "workspace_delete", payload)
        target = resolve_workspace_path(WORKSPACE, path)
        if not target.exists():
            return {"ok": False, "error": "path does not exist"}
        if target.is_dir():
            if recursive:
                shutil.rmtree(target)
            else:
                target.rmdir()
        else:
            target.unlink()
        return {"ok": True, "path": path, "deleted": True}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


async def _runner_exec(payload: dict) -> dict:
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_unix_connection(SOCKET_PATH), timeout=3
        )
        writer.write(
            json.dumps({"action": "exec", "payload": payload}, ensure_ascii=False).encode()
            + b"\n"
        )
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), timeout=payload["timeout"] + 10)
        writer.close()
        await writer.wait_closed()
        return json.loads(line)
    except (OSError, asyncio.TimeoutError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": f"isolated runner unavailable: {exc}"}


@mcp.tool()
async def workspace_exec(
    argv: list[str], cwd: str = ".", timeout: int = 30, approval_token: str = ""
) -> dict:
    """Run a bounded argv command without shell/network/secrets; arbitrary code needs owner approval."""
    timeout = max(1, min(int(timeout), 120))
    payload = {"argv": argv, "cwd": cwd, "timeout": timeout}
    policy = command_policy(argv)
    if policy.decision == "forbidden":
        return {"ok": False, "error": policy.reason, "outcome": "forbidden"}
    try:
        resolve_workspace_path(WORKSPACE, cwd, allow_root=True)
        if policy.decision == "approval":
            if not approval_token:
                return _approval_payload("workspace_exec", payload, policy.reason)
            _authorize(approval_token, "workspace_exec", payload)
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    return await _runner_exec({**payload, "output_limit": MAX_OUTPUT})


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
