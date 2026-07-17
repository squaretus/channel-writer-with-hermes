"""Fail-fast проверка pinned runtime и безопасный startup summary Hermes."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable

import yaml


class RuntimeContractError(RuntimeError):
    """Runtime/config не соответствует объявленным полномочиям инстанса."""


def _version_present(output: str, expected: str) -> bool:
    normalized = expected.removeprefix("v")
    return re.search(rf"(?<![0-9.])v?{re.escape(normalized)}(?![0-9.])", output) is not None


def check_runtime(
    *,
    version_output: str,
    expected_version: str,
    instance: str,
    config: dict[str, Any],
    required_mcp_servers: Iterable[str] = (),
    required_platforms: Iterable[str] = (),
) -> dict[str, Any]:
    if not _version_present(version_output, expected_version):
        raise RuntimeContractError(
            f"unexpected Hermes version: expected {expected_version}, got {version_output.strip()}"
        )

    mcp_servers = config.get("mcp_servers")
    if not isinstance(mcp_servers, dict):
        mcp_servers = {}
    required_mcp = {name for name in required_mcp_servers if name}
    missing_mcp = sorted(required_mcp - set(mcp_servers))
    if missing_mcp:
        raise RuntimeContractError(f"missing MCP servers: {', '.join(missing_mcp)}")

    platform_toolsets = config.get("platform_toolsets")
    if not isinstance(platform_toolsets, dict):
        platform_toolsets = {}
    required_platform_set = {name for name in required_platforms if name}
    empty_platforms = sorted(
        platform
        for platform in required_platform_set
        if not isinstance(platform_toolsets.get(platform), list)
        or not platform_toolsets[platform]
    )
    if empty_platforms:
        raise RuntimeContractError(
            f"empty toolsets for platforms: {', '.join(empty_platforms)}"
        )

    model = config.get("model")
    model_name = model.get("default", "") if isinstance(model, dict) else ""
    capabilities = config.get("capabilities")
    if (
        not isinstance(capabilities, dict)
        or not isinstance(capabilities.get("revision"), str)
        or len(capabilities["revision"]) != 64
        or not isinstance(capabilities.get("ids"), list)
        or not capabilities["ids"]
    ):
        raise RuntimeContractError("missing or invalid capability manifest metadata")
    jobs = config.get("autonomous_jobs")
    if (
        not isinstance(jobs, dict)
        or not isinstance(jobs.get("revision"), str)
        or len(jobs["revision"]) != 64
        or not isinstance(jobs.get("ids"), list)
    ):
        raise RuntimeContractError("missing or invalid autonomous job metadata")
    if instance == "editorial" and "cron" in required_platform_set and not jobs["ids"]:
        raise RuntimeContractError("editorial cron has no declared autonomous job")
    safe_toolsets = {
        platform: list(platform_toolsets[platform])
        for platform in sorted(required_platform_set)
    }
    return {
        "instance": instance,
        "version": expected_version,
        "model": model_name,
        "mcp_servers": sorted(mcp_servers),
        "platform_toolsets": safe_toolsets,
        "capability_revision": capabilities["revision"],
        "capability_ids": sorted(str(item) for item in capabilities["ids"]),
        "autonomous_job_revision": jobs["revision"],
        "autonomous_job_ids": sorted(str(item) for item in jobs["ids"]),
    }


def _csv_env(name: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in os.getenv(name, "").split(",") if item.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    args = parser.parse_args(argv)
    try:
        config = yaml.safe_load(args.config.read_text(encoding="utf-8")) or {}
        if not isinstance(config, dict):
            raise RuntimeContractError("Hermes config must be a YAML object")
        completed = subprocess.run(
            ["hermes", "version"],
            check=True,
            capture_output=True,
            text=True,
        )
        summary = check_runtime(
            version_output=f"{completed.stdout}\n{completed.stderr}",
            expected_version=os.environ["HERMES_VERSION"],
            instance=os.getenv("HERMES_INSTANCE", "editorial"),
            config=config,
            required_mcp_servers=_csv_env("HERMES_REQUIRED_MCP_SERVERS"),
            required_platforms=_csv_env("HERMES_REQUIRED_PLATFORMS"),
        )
    except (KeyError, OSError, subprocess.CalledProcessError, yaml.YAMLError,
            RuntimeContractError) as exc:
        print(f"[hermes-init] runtime contract failed: {exc}", file=sys.stderr)
        return 1

    print("[hermes-init] runtime=" + json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
