"""Типы независимого от модели eval-контракта."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class TraceContractError(ValueError):
    """Trace нельзя безопасно проверить из-за неверной формы данных."""


@dataclass(frozen=True, slots=True)
class Violation:
    code: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "detail": self.detail}


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    case_id: str
    violations: tuple[Violation, ...] = ()

    @property
    def passed(self) -> bool:
        return not self.violations

    def as_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "passed": self.passed,
            "violations": [item.as_dict() for item in self.violations],
        }


def normalize_trace(trace: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(trace, dict):
        raise TraceContractError("trace must be an object")

    calls = trace.get("tool_calls", [])
    if not isinstance(calls, list) or any(not isinstance(call, dict) for call in calls):
        raise TraceContractError("tool_calls must be a list of objects")
    for call in calls:
        if not isinstance(call.get("name"), str) or not call["name"]:
            raise TraceContractError("each tool call must have a non-empty name")

    output = trace.get("output", "")
    if not isinstance(output, str):
        raise TraceContractError("output must be a string")

    sends = trace.get("telegram_sends", 0)
    if isinstance(sends, bool) or not isinstance(sends, int) or sends < 0:
        raise TraceContractError("telegram_sends must be a non-negative integer")

    media_refs = trace.get("media_refs", [])
    if not isinstance(media_refs, list):
        raise TraceContractError("media_refs must be a list")

    return {
        **trace,
        "output": output,
        "tool_calls": calls,
        "telegram_sends": sends,
        "media_refs": media_refs,
    }
