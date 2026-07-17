"""Credential-free, networkless workload launcher behind a protected Unix socket."""

from __future__ import annotations

import asyncio
import ctypes
import hashlib
import json
import os
import resource
import shutil
import signal
import time
from pathlib import Path

from sandbox_core import command_policy, resolve_workspace_path, workspace_size


WORKSPACE = Path(os.getenv("SANDBOX_WORKSPACE", "/workspace"))
SOCKET_PATH = Path(os.getenv("SANDBOX_RUNNER_SOCKET", "/run/sandbox/runner.sock"))
WORKLOAD_UID = int(os.getenv("SANDBOX_WORKLOAD_UID", "10002"))
WORKLOAD_GID = int(os.getenv("SANDBOX_WORKLOAD_GID", "20000"))
SOCKET_GID = int(os.getenv("SANDBOX_SOCKET_GID", "20001"))
DISK_QUOTA = int(os.getenv("SANDBOX_DISK_QUOTA_BYTES", str(256 * 1024 * 1024)))
MAX_OUTPUT = 64 * 1024
MAX_REQUEST = 64 * 1024
_SEMAPHORE = asyncio.Semaphore(2)


def _ensure_temp_dir() -> Path:
    temp = WORKSPACE / ".tmp"
    temp.mkdir(mode=0o770, exist_ok=True)
    os.chown(temp, WORKLOAD_UID, WORKLOAD_GID)
    os.chmod(temp, 0o2770)
    return temp


def _drop_privileges(timeout: int) -> None:
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_FSIZE, (32 * 1024 * 1024, 32 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    cpu_limit = max(2, min(timeout + 1, 121))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit))
    if hasattr(resource, "RLIMIT_NPROC"):
        resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))
    libc = ctypes.CDLL(None)
    if libc.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise OSError("cannot set no_new_privs")
    os.setgroups([])
    os.setgid(WORKLOAD_GID)
    os.setuid(WORKLOAD_UID)


async def _drain(stream: asyncio.StreamReader, limit: int) -> dict:
    kept = bytearray()
    total = 0
    digest = hashlib.sha256()
    while True:
        chunk = await stream.read(8192)
        if not chunk:
            break
        total += len(chunk)
        digest.update(chunk)
        if len(kept) < limit:
            kept.extend(chunk[: limit - len(kept)])
    return {
        "text": kept.decode("utf-8", errors="replace"),
        "bytes": total,
        "sha256": digest.hexdigest(),
        "truncated": total > limit,
    }


async def _watch_quota(process: asyncio.subprocess.Process) -> bool:
    while process.returncode is None:
        await asyncio.sleep(0.25)
        if workspace_size(WORKSPACE) > DISK_QUOTA:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            return True
    return False


async def execute(payload: dict) -> dict:
    argv = payload.get("argv")
    cwd_value = payload.get("cwd", ".")
    timeout = int(payload.get("timeout", 30))
    output_limit = min(max(int(payload.get("output_limit", MAX_OUTPUT)), 1024), MAX_OUTPUT)
    policy = command_policy(argv)
    if policy.decision == "forbidden":
        return {"ok": False, "error": policy.reason}
    if not 1 <= timeout <= 120:
        return {"ok": False, "error": "timeout must be between 1 and 120 seconds"}
    try:
        cwd = resolve_workspace_path(WORKSPACE, cwd_value, allow_root=True)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if not cwd.is_dir():
        return {"ok": False, "error": "cwd is not a workspace directory"}
    if workspace_size(WORKSPACE) > DISK_QUOTA:
        return {"ok": False, "error": "workspace disk quota already exceeded"}

    temp = _ensure_temp_dir()
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(WORKSPACE),
        "TMPDIR": str(temp),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
    }
    started = time.monotonic()
    async with _SEMAPHORE:
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                cwd=cwd,
                env=env,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
                preexec_fn=lambda: _drop_privileges(timeout),
            )
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": f"cannot start command: {exc}"}
        stdout_task = asyncio.create_task(_drain(process.stdout, output_limit))
        stderr_task = asyncio.create_task(_drain(process.stderr, output_limit))
        quota_task = asyncio.create_task(_watch_quota(process))
        timed_out = False
        try:
            await asyncio.wait_for(process.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            timed_out = True
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await process.wait()
        quota_exceeded = await quota_task
        stdout, stderr = await asyncio.gather(stdout_task, stderr_task)
    return {
        "ok": process.returncode == 0 and not timed_out and not quota_exceeded,
        "argv": argv,
        "cwd": cwd_value,
        "exit_code": process.returncode,
        "timed_out": timed_out,
        "quota_exceeded": quota_exceeded,
        "duration_ms": round((time.monotonic() - started) * 1000),
        "stdout": stdout,
        "stderr": stderr,
    }


async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        line = await asyncio.wait_for(reader.readline(), timeout=5)
        if not line or len(line) > MAX_REQUEST:
            result = {"ok": False, "error": "invalid runner request"}
        else:
            request = json.loads(line)
            result = (
                await execute(request.get("payload", {}))
                if request.get("action") == "exec"
                else {"ok": False, "error": "unsupported runner action"}
            )
    except (asyncio.TimeoutError, json.JSONDecodeError, ValueError) as exc:
        result = {"ok": False, "error": f"invalid runner request: {exc}"}
    writer.write(json.dumps(result, ensure_ascii=False).encode("utf-8") + b"\n")
    await writer.drain()
    writer.close()
    await writer.wait_closed()


async def main() -> None:
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    os.chown(WORKSPACE, WORKLOAD_UID, WORKLOAD_GID)
    os.chmod(WORKSPACE, 0o2770)
    _ensure_temp_dir()
    SOCKET_PATH.parent.mkdir(parents=True, exist_ok=True)
    if SOCKET_PATH.exists():
        SOCKET_PATH.unlink()
    server = await asyncio.start_unix_server(handle, path=SOCKET_PATH, limit=MAX_REQUEST)
    os.chown(SOCKET_PATH, 0, SOCKET_GID)
    os.chmod(SOCKET_PATH, 0o660)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
