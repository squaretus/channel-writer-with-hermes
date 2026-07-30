"""Strict autonomous-job manifests with no ambient capability inheritance."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

if __package__:
    from .capability_manifest import CapabilityManifest
else:
    from capability_manifest import CapabilityManifest


class JobManifestError(ValueError):
    pass


_ID = re.compile(r"^[a-z][a-z0-9-]{2,63}$")
_FIELDS = {
    "id", "instance", "context", "model_route", "capabilities",
    "idempotency_key", "slot", "finish_tool", "outcomes",
}
_CONTEXTS = {"cron", "api_server"}
_SLOTS = {"hour", "day", "week", "manual"}


@dataclass(frozen=True, slots=True)
class AutonomousJob:
    id: str
    instance: str
    context: str
    model_route: str
    capabilities: tuple[str, ...]
    idempotency_key: str
    slot: str
    finish_tool: str
    outcomes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CompiledJobs:
    instance: str
    jobs: tuple[AutonomousJob, ...]
    revision: str


def _string_list(data: dict[str, Any], key: str) -> tuple[str, ...]:
    value = data.get(key)
    if not isinstance(value, list) or not value or any(
        not isinstance(item, str) or not item for item in value
    ):
        raise JobManifestError(f"{key} must be a non-empty string list")
    if len(set(value)) != len(value):
        raise JobManifestError(f"{key} contains duplicates")
    return tuple(value)


def _parse(data: Any, source: Path) -> AutonomousJob:
    if not isinstance(data, dict):
        raise JobManifestError(f"{source.name} must contain an object")
    unknown = set(data) - _FIELDS
    missing = _FIELDS - set(data)
    if unknown:
        raise JobManifestError(f"{source.name} has unknown fields: {', '.join(sorted(unknown))}")
    if missing:
        raise JobManifestError(f"{source.name} has no {', '.join(sorted(missing))}")
    identifier = data["id"]
    if not isinstance(identifier, str) or not _ID.fullmatch(identifier):
        raise JobManifestError(f"invalid job id in {source.name}")
    if data["instance"] not in {"personal", "editorial"}:
        raise JobManifestError(f"invalid instance in {source.name}")
    if data["context"] not in _CONTEXTS:
        raise JobManifestError(f"invalid context in {source.name}")
    if data["slot"] not in _SLOTS:
        raise JobManifestError(f"invalid slot in {source.name}")
    for key in ("model_route", "idempotency_key", "finish_tool"):
        if not isinstance(data[key], str) or not data[key].strip():
            raise JobManifestError(f"invalid {key} in {source.name}")
    return AutonomousJob(
        id=identifier,
        instance=data["instance"],
        context=data["context"],
        model_route=data["model_route"].strip(),
        capabilities=_string_list(data, "capabilities"),
        idempotency_key=data["idempotency_key"].strip(),
        slot=data["slot"],
        finish_tool=data["finish_tool"].strip(),
        outcomes=_string_list(data, "outcomes"),
    )


def load_jobs(path: Path) -> tuple[AutonomousJob, ...]:
    files = sorted((*path.glob("*.yaml"), *path.glob("*.yml"))) if path.is_dir() else [path]
    if not files:
        raise JobManifestError(f"no autonomous job manifests found: {path}")
    jobs: list[AutonomousJob] = []
    seen: set[str] = set()
    for source in files:
        try:
            data = yaml.safe_load(source.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise JobManifestError(f"cannot read {source}: {exc}") from exc
        job = _parse(data, source)
        if job.id in seen:
            raise JobManifestError(f"duplicate autonomous job id: {job.id}")
        seen.add(job.id)
        jobs.append(job)
    return tuple(jobs)


def compile_instance(
    jobs: Iterable[AutonomousJob],
    capabilities: Iterable[CapabilityManifest],
    instance: str,
) -> CompiledJobs:
    by_id = {item.id: item for item in capabilities}
    selected = tuple(job for job in jobs if job.instance == instance)
    for job in selected:
        tools: set[str] = set()
        for capability_id in job.capabilities:
            capability = by_id.get(capability_id)
            if capability is None:
                raise JobManifestError(f"unknown capability {capability_id} in job {job.id}")
            if capability.instance != job.instance or job.context not in capability.contexts:
                raise JobManifestError(
                    f"capability {capability_id} is not valid for {job.instance}/{job.context}"
                )
            tools.update(capability.tools)
        if job.finish_tool not in tools:
            raise JobManifestError(
                f"finish tool {job.finish_tool} is absent from job {job.id} capabilities"
            )
    canonical = json.dumps(
        [asdict(job) for job in sorted(selected, key=lambda value: value.id)],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return CompiledJobs(
        instance=instance,
        jobs=selected,
        revision=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    )
