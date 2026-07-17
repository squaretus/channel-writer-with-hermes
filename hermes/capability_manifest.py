"""Strict loader/compiler for declarative Hermes MCP capabilities."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml


class ManifestError(ValueError):
    pass


_ID = re.compile(r"^[a-z][a-z0-9-]{2,63}$")
_ENV = re.compile(r"^[A-Z][A-Z0-9_]{2,127}$")
_CONTEXTS = {"telegram", "cron", "api_server"}
_RISKS = {"read", "internal_control", "approval_control", "workspace_write", "external_write", "autonomous_write"}
_CONFIRMATIONS = {"never", "tool_guarded", "always"}
_OWNERSHIP = {"repo-managed", "installed", "agent-learned"}
_WRITE_RISKS = {"workspace_write", "external_write", "autonomous_write"}
_FIELDS = {
    "id", "description", "instance", "contexts", "server", "endpoint_env", "token_env",
    "tools", "risk", "confirmation", "secrets", "network", "ownership", "delegates",
}


@dataclass(frozen=True, slots=True)
class CapabilityManifest:
    id: str
    description: str
    instance: str
    contexts: tuple[str, ...]
    server: str
    endpoint_env: str
    token_env: str
    tools: tuple[str, ...]
    risk: str
    confirmation: str
    secrets: tuple[str, ...]
    network: str
    ownership: str
    delegates: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CompiledCapabilities:
    instance: str
    servers: dict[str, dict[str, Any]]
    context_servers: dict[str, tuple[str, ...]]
    capability_ids: tuple[str, ...]
    revision: str


def _strings(data: dict, key: str, *, allowed: set[str] | None = None) -> tuple[str, ...]:
    value = data.get(key)
    if not isinstance(value, list) or not value or any(not isinstance(item, str) or not item for item in value):
        raise ManifestError(f"{key} must be a non-empty string list")
    if len(set(value)) != len(value):
        raise ManifestError(f"{key} contains duplicates")
    if allowed is not None and not set(value) <= allowed:
        raise ManifestError(f"{key} contains unsupported values")
    return tuple(value)


def _parse(data: Any, source: Path) -> CapabilityManifest:
    if not isinstance(data, dict):
        raise ManifestError(f"{source.name} must contain an object")
    unknown = set(data) - _FIELDS
    if unknown:
        raise ManifestError(f"{source.name} has unknown fields: {', '.join(sorted(unknown))}")
    for key in _FIELDS - {"description", "delegates"}:
        if key not in data:
            raise ManifestError(f"{source.name} has no {key}")
    identifier = data["id"]
    server = data["server"]
    network = data["network"]
    if not isinstance(identifier, str) or not _ID.fullmatch(identifier):
        raise ManifestError(f"invalid capability id in {source.name}")
    if not isinstance(server, str) or not _ID.fullmatch(server):
        raise ManifestError(f"invalid server in {source.name}")
    if not isinstance(network, str) or not _ID.fullmatch(network):
        raise ManifestError(f"invalid network in {source.name}")
    instance = data["instance"]
    if instance not in {"personal", "editorial"}:
        raise ManifestError(f"invalid instance in {source.name}")
    endpoint_env = data["endpoint_env"]
    token_env = data["token_env"]
    if not isinstance(endpoint_env, str) or not _ENV.fullmatch(endpoint_env):
        raise ManifestError(f"invalid endpoint_env in {source.name}")
    if not isinstance(token_env, str) or not _ENV.fullmatch(token_env):
        raise ManifestError(f"invalid token_env in {source.name}")
    contexts = _strings(data, "contexts", allowed=_CONTEXTS)
    tools = _strings(data, "tools")
    secrets = _strings(data, "secrets")
    if any(not _ENV.fullmatch(item) for item in secrets) or token_env not in secrets:
        raise ManifestError(f"secrets must include token_env in {source.name}")
    risk = data["risk"]
    confirmation = data["confirmation"]
    ownership = data["ownership"]
    if risk not in _RISKS:
        raise ManifestError(f"invalid risk in {source.name}")
    if confirmation not in _CONFIRMATIONS:
        raise ManifestError(f"invalid confirmation in {source.name}")
    if risk == "read" and confirmation != "never":
        raise ManifestError(f"read capability confirmation must be never in {source.name}")
    if risk in _WRITE_RISKS and confirmation == "never":
        raise ManifestError(f"write capability requires confirmation in {source.name}")
    if ownership not in _OWNERSHIP:
        raise ManifestError(f"invalid ownership in {source.name}")
    description = data.get("description", "")
    if not isinstance(description, str):
        raise ManifestError(f"description must be a string in {source.name}")
    delegates_value = data.get("delegates", [])
    if (
        not isinstance(delegates_value, list)
        or any(not isinstance(item, str) or not _ID.fullmatch(item) for item in delegates_value)
        or len(set(delegates_value)) != len(delegates_value)
    ):
        raise ManifestError(f"delegates must be a unique capability id list in {source.name}")
    if delegates_value and instance != "personal":
        raise ManifestError(f"only personal capabilities may delegate in {source.name}")
    return CapabilityManifest(
        id=identifier,
        description=description.strip(),
        instance=instance,
        contexts=contexts,
        server=server,
        endpoint_env=endpoint_env,
        token_env=token_env,
        tools=tools,
        risk=risk,
        confirmation=confirmation,
        secrets=secrets,
        network=network,
        ownership=ownership,
        delegates=tuple(delegates_value),
    )


def load_manifests(path: Path) -> tuple[CapabilityManifest, ...]:
    files = sorted((*path.glob("*.yaml"), *path.glob("*.yml"))) if path.is_dir() else [path]
    if not files:
        raise ManifestError(f"no capability manifests found: {path}")
    result: list[CapabilityManifest] = []
    seen: set[str] = set()
    for source in files:
        try:
            data = yaml.safe_load(source.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ManifestError(f"cannot read {source}: {exc}") from exc
        item = _parse(data, source)
        if item.id in seen:
            raise ManifestError(f"duplicate capability id: {item.id}")
        seen.add(item.id)
        result.append(item)
    by_id = {item.id: item for item in result}
    for item in result:
        for delegated_id in item.delegates:
            target = by_id.get(delegated_id)
            if target is None:
                raise ManifestError(f"unknown delegated capability: {delegated_id}")
            if target.instance == "personal":
                raise ManifestError(f"personal capability cannot delegate to personal: {delegated_id}")
    return tuple(result)


def compile_instance(
    manifests: tuple[CapabilityManifest, ...] | list[CapabilityManifest], instance: str
) -> CompiledCapabilities:
    selected = [item for item in manifests if item.instance == instance]
    if not selected:
        raise ManifestError(f"no capabilities for instance: {instance}")
    servers: dict[str, dict[str, Any]] = {}
    context_servers: dict[str, list[str]] = {}
    for item in selected:
        contract = (item.endpoint_env, item.token_env, item.network)
        server = servers.setdefault(
            item.server,
            {
                "endpoint_env": item.endpoint_env,
                "token_env": item.token_env,
                "network": item.network,
                "tools": [],
                "capability_ids": [],
            },
        )
        if (server["endpoint_env"], server["token_env"], server["network"]) != contract:
            raise ManifestError(f"conflicting server contract: {item.server}")
        for tool in item.tools:
            if tool not in server["tools"]:
                server["tools"].append(tool)
        server["capability_ids"].append(item.id)
        for context in item.contexts:
            names = context_servers.setdefault(context, [])
            if item.server not in names:
                names.append(item.server)
    normalized_servers = {
        name: {
            **value,
            "tools": tuple(value["tools"]),
            "capability_ids": tuple(value["capability_ids"]),
        }
        for name, value in servers.items()
    }
    canonical = json.dumps(
        [asdict(item) for item in sorted(selected, key=lambda value: value.id)],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return CompiledCapabilities(
        instance=instance,
        servers=normalized_servers,
        context_servers={key: tuple(value) for key, value in context_servers.items()},
        capability_ids=tuple(item.id for item in selected),
        revision=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    )
