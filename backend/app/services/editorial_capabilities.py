"""Read-only catalog of specialist skills exposed to the personal orchestrator."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

from app.config import settings


def _metadata(path: Path) -> dict[str, Any]:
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


_DELEGATION_MODES = {"research", "draft", "task"}


def _delegation_modes(metadata: dict[str, Any]) -> list[str]:
    value = metadata.get("delegation_modes", [])
    if not isinstance(value, list):
        return []
    return [
        item
        for item in value
        if isinstance(item, str) and item in _DELEGATION_MODES
    ]


def repo_managed_editorial_skills() -> list[dict[str, Any]]:
    configured = settings.hermes_repo_skills_dir
    if not configured:
        return []
    root = Path(configured)
    if not root.is_dir():
        return []
    resolved_root = root.resolve()
    skills: list[dict[str, str]] = []
    seen: set[str] = set()
    for path in sorted(root.rglob("SKILL.md")):
        if path.is_symlink():
            continue
        try:
            path.resolve().relative_to(resolved_root)
        except (OSError, ValueError):
            continue
        metadata = _metadata(path)
        name = str(metadata.get("name") or path.parent.name).strip()
        if not name or name in seen:
            continue
        raw = path.read_bytes()
        skills.append({
            "name": name,
            "version": str(metadata.get("version") or ""),
            "description": str(metadata.get("description") or ""),
            "content_hash": hashlib.sha256(raw).hexdigest(),
            "delegation_modes": _delegation_modes(metadata),
        })
        seen.add(name)
        if len(skills) >= 1000:
            break
    return skills


def editorial_capability_catalog() -> dict[str, object]:
    return {
        "modes": ["research", "draft", "task"],
        "skills": repo_managed_editorial_skills(),
        "publication": "direct personal guarded tools only; delegated runs cannot publish",
    }
