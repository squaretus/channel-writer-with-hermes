"""Read-only provenance inventory for persistent and repo-managed Hermes skills."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True, slots=True)
class SkillInventoryItem:
    name: str
    instance: str
    ownership: str
    version: str
    source: str
    content_hash: str
    state: str
    pinned: bool
    created_at: str | None
    last_used_at: str | None
    updated_at: datetime


def _json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _bundled(root: Path) -> set[str]:
    try:
        return {
            line.split(":", 1)[0].strip()
            for line in (root / ".bundled_manifest").read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
    except OSError:
        return set()


def _installed(root: Path) -> set[str]:
    installed = _json(root / ".hub" / "lock.json").get("installed", {})
    return set(installed) if isinstance(installed, dict) else set()


def _frontmatter(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")[:64_000]
    except OSError:
        return {}
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end < 0:
        return {}
    try:
        value = yaml.safe_load(text[4:end]) or {}
    except yaml.YAMLError:
        return {}
    return value if isinstance(value, dict) else {}


def _skill_paths(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    resolved_root = root.resolve()
    result: list[Path] = []
    for path in root.rglob("SKILL.md"):
        if path.is_symlink():
            continue
        try:
            resolved = path.resolve()
            resolved.relative_to(resolved_root)
        except (OSError, ValueError):
            continue
        if any(parent.is_symlink() for parent in path.parents if parent != root.parent):
            continue
        result.append(path)
        if len(result) >= 1000:
            break
    return result


def _record(
    *, path: Path, root: Path, instance: str, ownership: str, usage: dict[str, Any], prefix: str
) -> SkillInventoryItem:
    raw = path.read_bytes()
    metadata = _frontmatter(path)
    name = str(metadata.get("name") or path.parent.name)
    version = str(metadata.get("version") or "")
    activity = usage.get(name, {}) if isinstance(usage.get(name), dict) else {}
    return SkillInventoryItem(
        name=name,
        instance=instance,
        ownership=ownership,
        version=version,
        source=f"{prefix}:{path.relative_to(root)}",
        content_hash=hashlib.sha256(raw).hexdigest(),
        state=str(activity.get("state") or "active"),
        pinned=bool(activity.get("pinned", False)),
        created_at=str(activity["created_at"]) if activity.get("created_at") else None,
        last_used_at=str(activity["last_used_at"]) if activity.get("last_used_at") else None,
        updated_at=datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc),
    )


def scan_skill_inventory(
    *, instance: str, local_root: Path, repo_root: Path | None = None
) -> list[SkillInventoryItem]:
    bundled = _bundled(local_root)
    installed = _installed(local_root)
    usage = _json(local_root / ".usage.json")
    items: list[SkillInventoryItem] = []
    for path in _skill_paths(local_root):
        metadata = _frontmatter(path)
        name = str(metadata.get("name") or path.parent.name)
        activity = usage.get(name, {}) if isinstance(usage.get(name), dict) else {}
        if name in bundled:
            ownership = "bundled"
        elif name in installed:
            ownership = "installed"
        elif activity.get("created_by") == "agent" or activity.get("agent_created") is True:
            ownership = "agent-learned"
        else:
            ownership = "manual"
        items.append(
            _record(
                path=path, root=local_root, instance=instance, ownership=ownership,
                usage=usage, prefix="hermes",
            )
        )
    if repo_root is not None:
        for path in _skill_paths(repo_root):
            items.append(
                _record(
                    path=path, root=repo_root, instance=instance, ownership="repo-managed",
                    usage={}, prefix="repo",
                )
            )
    return sorted(items, key=lambda item: (item.ownership, item.name, item.source))
