"""Pure guards shared by sandbox MCP and its tests."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path


class PathViolation(ValueError):
    pass


def resolve_workspace_path(root: Path, relative: str, *, allow_root: bool = False) -> Path:
    if not isinstance(relative, str) or not relative or "\x00" in relative:
        raise PathViolation("path must be a non-empty relative string")
    raw = Path(relative)
    if raw.is_absolute():
        raise PathViolation("absolute paths are forbidden")
    if ".." in raw.parts:
        raise PathViolation("path traversal is forbidden")
    root = root.resolve()
    current = root
    for part in raw.parts:
        if part in {"", "."}:
            continue
        current = current / part
        if current.is_symlink():
            raise PathViolation("symlink traversal is forbidden")
    resolved = (root / raw).resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise PathViolation("path escapes workspace") from exc
    if resolved == root and not allow_root:
        raise PathViolation("operation on workspace root is forbidden")
    return resolved


def workspace_size(root: Path) -> int:
    total = 0
    pending = [root]
    while pending:
        directory = pending.pop()
        try:
            entries = list(os.scandir(directory))
        except FileNotFoundError:
            continue
        for entry in entries:
            try:
                mode = entry.stat(follow_symlinks=False).st_mode
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(mode):
                continue
            if stat.S_ISDIR(mode):
                pending.append(Path(entry.path))
            elif stat.S_ISREG(mode):
                total += entry.stat(follow_symlinks=False).st_size
    return total


@dataclass(frozen=True, slots=True)
class CommandPolicy:
    decision: str  # safe | approval | forbidden
    reason: str


_FORBIDDEN = {
    "bash", "sh", "zsh", "dash", "fish",
    "curl", "wget", "ssh", "scp", "sftp", "nc", "ncat", "netcat", "socat",
    "sudo", "su", "doas", "mount", "umount", "nsenter", "unshare", "setpriv",
    "kill", "killall", "pkill", "reboot", "shutdown", "dd", "mkfs", "mknod",
    "strace", "gdb", "docker", "podman",
}
_SAFE_SIMPLE = {"ls", "pwd", "wc", "head", "tail", "sort", "uniq"}
_SAFE_GIT = {"status", "diff", "log", "show", "rev-parse"}
_SAFE_PYTHON_MODULES = {"pytest", "compileall"}


def command_policy(argv: list[str]) -> CommandPolicy:
    if not isinstance(argv, list) or not argv or not all(isinstance(v, str) and v for v in argv):
        return CommandPolicy("forbidden", "argv must be a non-empty string list")
    if len(argv) > 64 or sum(len(value) for value in argv) > 16_000:
        return CommandPolicy("forbidden", "command is too large")
    executable = Path(argv[0]).name
    if executable in _FORBIDDEN:
        return CommandPolicy("forbidden", f"{executable} is not available in isolated workspace")
    if executable in _SAFE_SIMPLE:
        return CommandPolicy("safe", "bounded read-only command")
    if executable == "rg":
        if any(value == "--pre" or value.startswith("--pre=") for value in argv[1:]):
            return CommandPolicy("forbidden", "rg --pre can execute external programs")
        return CommandPolicy("safe", "bounded workspace search")
    if executable == "git" and len(argv) > 1 and argv[1] in _SAFE_GIT:
        return CommandPolicy("safe", "read-only git command")
    if executable in {"python", "python3"}:
        if len(argv) > 2 and argv[1] == "-m" and argv[2] in _SAFE_PYTHON_MODULES:
            return CommandPolicy("safe", "bounded verification command")
        return CommandPolicy("approval", "arbitrary Python execution requires owner approval")
    return CommandPolicy("approval", "command may mutate workspace and requires owner approval")
