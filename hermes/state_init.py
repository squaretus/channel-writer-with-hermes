"""Инициализация полного HERMES_HOME и одноразовая legacy → editorial миграция."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path


_MARKER = ".tgchan-v2-migrated"
_LEGACY_FILES = ("state.db", "state.db-wal", "state.db-shm", "SOUL.md")


def _seed_atomic(source: Path, destination: Path) -> None:
    temporary = destination.with_name(f".{destination.name}.seed-{os.getpid()}")
    shutil.copy2(source, temporary)
    os.replace(temporary, destination)


def _migrate_editorial(home: Path, legacy_home: Path) -> list[str]:
    marker = home / _MARKER
    if marker.exists() or not legacy_home.is_dir():
        return []

    migrated: list[str] = []
    legacy_has_state = False
    for name in _LEGACY_FILES:
        source = legacy_home / name
        if not source.is_file():
            continue
        legacy_has_state = True
        destination = home / name
        if not destination.exists():
            shutil.copy2(source, destination)
            migrated.append(name)

    source_cron = legacy_home / "cron"
    if source_cron.is_dir():
        legacy_has_state = True
        destination_cron = home / "cron"
        if not destination_cron.exists():
            shutil.copytree(source_cron, destination_cron)
            migrated.append("cron")

    if legacy_has_state:
        marker.write_text(
            json.dumps({"source": str(legacy_home), "copied": sorted(migrated)}, ensure_ascii=False)
            + "\n",
            encoding="utf-8",
        )
    return sorted(migrated)


def initialize_state(
    *,
    instance: str,
    home: Path,
    seed_soul: Path,
    legacy_home: Path | None = None,
) -> dict[str, object]:
    if instance not in {"personal", "editorial"}:
        raise ValueError(f"unknown Hermes instance: {instance}")
    home.mkdir(parents=True, exist_ok=True)
    migrated: list[str] = []
    if instance == "editorial" and legacy_home is not None:
        migrated = _migrate_editorial(home, legacy_home)

    soul_path = home / "SOUL.md"
    seeded = False
    if not soul_path.exists():
        _seed_atomic(seed_soul, soul_path)
        seeded = True
    return {"instance": instance, "home": str(home), "migrated": migrated, "seeded_soul": seeded}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True, choices=("personal", "editorial"))
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--seed-soul", required=True, type=Path)
    parser.add_argument("--legacy-home", type=Path)
    args = parser.parse_args()
    report = initialize_state(
        instance=args.instance,
        home=args.home,
        seed_soul=args.seed_soul,
        legacy_home=args.legacy_home,
    )
    print("[hermes-init] state=" + json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
