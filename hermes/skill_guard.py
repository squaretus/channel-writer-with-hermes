"""Fail closed when a mutable local skill shadows a repo-managed skill."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml


class SkillGuardError(RuntimeError):
    """The skill inventory is unsafe or cannot be verified."""


def _frontmatter_name(path: Path, *, root: Path) -> str:
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(root.resolve(strict=True))
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        raise SkillGuardError(f"unsafe skill path: {path}") from exc
    if path.is_symlink() or path.parent.is_symlink():
        raise SkillGuardError(f"symlinked skill path is forbidden: {path}")

    try:
        text = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise SkillGuardError(f"cannot read skill metadata: {path}") from exc
    if not text.startswith("---\n"):
        raise SkillGuardError(f"missing YAML frontmatter: {path}")
    end = text.find("\n---", 4)
    if end < 0:
        raise SkillGuardError(f"unterminated YAML frontmatter: {path}")
    try:
        metadata: Any = yaml.safe_load(text[4:end])
    except yaml.YAMLError as exc:
        raise SkillGuardError(f"invalid YAML frontmatter: {path}") from exc
    if not isinstance(metadata, dict):
        raise SkillGuardError(f"skill frontmatter must be a mapping: {path}")
    name = metadata.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SkillGuardError(f"skill name is required: {path}")
    return name.strip()


def _inventory(root: Path) -> set[str]:
    if not root.exists():
        return set()
    if not root.is_dir() or root.is_symlink():
        raise SkillGuardError(f"skill root must be a real directory: {root}")
    names: set[str] = set()
    for path in sorted(root.glob("*/SKILL.md")):
        name = _frontmatter_name(path, root=root)
        if name in names:
            raise SkillGuardError(f"duplicate skill name in {root}: {name}")
        names.add(name)
    return names


def verify_no_shadowing(*, local_root: Path, repo_root: Path) -> dict[str, Any]:
    """Return a safe inventory or reject mutable/repository name collisions."""

    local = _inventory(local_root)
    repo = _inventory(repo_root)
    conflicts = sorted(local & repo)
    if conflicts:
        raise SkillGuardError(
            "local skills shadow repo-managed skills: " + ", ".join(conflicts)
        )
    return {
        "local": len(local),
        "repo_managed": len(repo),
        "conflicts": conflicts,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", type=Path, required=True)
    parser.add_argument("--repo", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify_no_shadowing(local_root=args.local, repo_root=args.repo)
    except SkillGuardError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, **result}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
