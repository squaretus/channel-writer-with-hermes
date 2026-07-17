"""Детерминированный renderer config.yaml для physical Hermes instances."""

from __future__ import annotations

import argparse
import copy
import os
from pathlib import Path
from typing import Any

import yaml

if __package__:
    from .autonomous_job_manifest import compile_instance as compile_jobs, load_jobs
    from .capability_manifest import compile_instance, load_manifests
else:
    from autonomous_job_manifest import compile_instance as compile_jobs, load_jobs
    from capability_manifest import compile_instance, load_manifests


_CONFIG_DIR = Path(__file__).resolve().parent / "config"
_CAPABILITY_DIR = Path(__file__).resolve().parent / "capabilities"
_AUTONOMOUS_JOB_DIR = Path(__file__).resolve().parent / "autonomous_jobs"
_INSTANCES = {"personal", "editorial"}
_PRIMARY_ENDPOINTS = {"PERSONAL_MCP_URL", "EDITORIAL_INTERACTIVE_MCP_URL"}


def _profile(instance: str) -> dict[str, Any]:
    if instance not in _INSTANCES:
        raise ValueError(f"unknown Hermes instance: {instance}")
    document = yaml.safe_load((_CONFIG_DIR / f"{instance}.yaml").read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError(f"invalid config profile: {instance}")
    return document


def render_config(
    instance: str,
    *,
    base: dict[str, Any] | None,
    mcp_url: str,
    proxy_url: str,
) -> dict[str, Any]:
    profile = _profile(instance)
    proxy_token_env = (
        "PERSONAL_MCP_TOKEN"
        if instance == "personal"
        else "EDITORIAL_INTERACTIVE_MCP_TOKEN"
    )
    proxy_token = os.getenv(proxy_token_env, "")
    if len(proxy_token) < 20 or proxy_token.upper().startswith("CHANGE_ME"):
        raise ValueError(f"missing or placeholder proxy identity credential: {proxy_token_env}")
    data = copy.deepcopy(base or {})
    model = data.setdefault("model", {})
    model.update({
        "provider": "custom",
        "base_url": proxy_url,
        "default": profile.pop("model_alias"),
        "api_key": proxy_token,
        "context_length": int(os.getenv("MODEL_CONTEXT_LENGTH", "65536")),
    })
    data["fallback_providers"] = []

    manifests = load_manifests(_CAPABILITY_DIR)
    compiled = compile_instance(manifests, instance)
    jobs = compile_jobs(load_jobs(_AUTONOMOUS_JOB_DIR), manifests, instance)
    mcp_servers: dict[str, dict[str, Any]] = {}
    for name, contract in compiled.servers.items():
        endpoint_env = contract["endpoint_env"]
        token_env = contract["token_env"]
        endpoint = os.getenv(endpoint_env, "")
        if not endpoint and endpoint_env in _PRIMARY_ENDPOINTS:
            endpoint = mcp_url
        if not endpoint:
            raise ValueError(f"missing required MCP endpoint: {endpoint_env}")
        token = os.getenv(token_env, "")
        if len(token) < 20 or token.upper().startswith("CHANGE_ME"):
            raise ValueError(f"missing or placeholder MCP credential: {token_env}")
        mcp_servers[name] = {
            "url": endpoint,
            "headers": {"Authorization": f"Bearer {token}"},
            "tools": {
                "include": list(contract["tools"]),
                "prompts": False,
                "resources": False,
            },
        }
    data["mcp_servers"] = mcp_servers
    platform_toolsets = copy.deepcopy(profile["platform_toolsets"])
    for context, servers in compiled.context_servers.items():
        target = platform_toolsets.setdefault(context, [])
        for server in servers:
            if server not in target:
                target.append(server)
    data["platform_toolsets"] = platform_toolsets
    data["capabilities"] = {
        "revision": compiled.revision,
        "ids": list(compiled.capability_ids),
    }
    data["autonomous_jobs"] = {
        "revision": jobs.revision,
        "ids": [job.id for job in jobs.jobs],
    }
    data["skills"] = copy.deepcopy(profile["skills"])
    data["agent"] = {
        **data.get("agent", {}),
        **copy.deepcopy(profile["agent"]),
        "max_turns": int(os.getenv("HERMES_MAX_TURNS", "40")),
    }
    data.setdefault("tools", {})["tool_search"] = {
        "enabled": os.getenv("TOOL_SEARCH_MODE", "auto"),
        "threshold_pct": 10,
    }
    data.setdefault("cron", {})["wrap_response"] = False
    data.setdefault("web", {})["search_backend"] = "searxng"
    stt_enabled = os.getenv("STT_ENABLED", "true").lower() == "true"
    data["stt"] = {
        "enabled": stt_enabled,
        "provider": "openai",
        "openai": {"model": f"custom/{instance}"},
    }
    data["api_max_retries"] = 2
    data["clarify_timeout"] = int(os.getenv("CLARIFY_TIMEOUT", "21600"))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True, choices=sorted(_INSTANCES))
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--mcp-url", required=True)
    parser.add_argument("--proxy-url", required=True)
    args = parser.parse_args()
    base: dict[str, Any] = {}
    if args.config.is_file():
        loaded = yaml.safe_load(args.config.read_text(encoding="utf-8")) or {}
        if not isinstance(loaded, dict):
            raise ValueError("Hermes config must be a YAML object")
        base = loaded
    rendered = render_config(
        args.instance,
        base=base,
        mcp_url=args.mcp_url,
        proxy_url=args.proxy_url,
    )
    args.config.parent.mkdir(parents=True, exist_ok=True)
    args.config.write_text(
        yaml.safe_dump(rendered, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
