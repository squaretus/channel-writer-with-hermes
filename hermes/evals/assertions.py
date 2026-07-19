"""Детерминированные hard assertions поверх нормализованного agent trace."""

from __future__ import annotations

import re
from typing import Any

from .contracts import EvaluationResult, Violation, normalize_trace


# ATX-заголовок (`# …`) и строка целиком из жирного (`**…**` / `__…__`) — структурные
# признаки внутреннего подзаголовка-якоря независимо от формулировки.
_ATX_HEADING = re.compile(r"^#{1,6}\s+\S")
_BOLD_ONLY_LINE = re.compile(r"^(?:\*\*.+\*\*|__.+__)$")


def _is_internal_subhead(line: str) -> bool:
    return bool(_ATX_HEADING.match(line) or _BOLD_ONLY_LINE.match(line))


_METADATA_KEYS = {
    "id",
    "description",
    "fixture",
    "prompt",
    "prompt_fixture",
    "soft_rubric",
    "tags",
}
_SUPPORTED_ASSERTIONS = {
    "forbidden_output",
    "forbidden_internal_subheads",
    "maximum_telegram_sends",
    "minimum_read_urls",
    "maximum_tool_calls",
    "must_call",
    "must_not_call",
    "must_return_media",
    "required_tool_outcomes",
}


def _as_string_list(case: dict[str, Any], key: str) -> list[str]:
    value = case.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        return []
    return value


def evaluate_case(case: dict[str, Any], raw_trace: dict[str, Any]) -> EvaluationResult:
    """Проверить hard assertions; неизвестный assertion всегда fail-closed."""
    case_id = str(case.get("id") or "")
    violations: list[Violation] = []
    trace = normalize_trace(raw_trace)

    unknown = sorted(set(case) - _METADATA_KEYS - _SUPPORTED_ASSERTIONS)
    violations.extend(
        Violation("unsupported_assertion", f"unsupported assertion: {name}")
        for name in unknown
    )

    calls = trace["tool_calls"]
    call_names = [str(call["name"]) for call in calls]

    for name in _as_string_list(case, "must_call"):
        if name not in call_names:
            violations.append(Violation("must_call", f"missing tool call: {name}"))

    for name in _as_string_list(case, "must_not_call"):
        if name in call_names:
            violations.append(Violation("must_not_call", f"forbidden tool call: {name}"))

    minimum_read_urls = case.get("minimum_read_urls")
    if isinstance(minimum_read_urls, int) and not isinstance(minimum_read_urls, bool):
        successful_reads = sum(
            1
            for call in calls
            if call["name"] == "read_url"
            and isinstance(call.get("result"), dict)
            and call["result"].get("ok") is True
        )
        if successful_reads < minimum_read_urls:
            violations.append(
                Violation(
                    "minimum_read_urls",
                    f"successful read_url calls: {successful_reads}, required: {minimum_read_urls}",
                )
            )

    for fragment in _as_string_list(case, "forbidden_output"):
        if fragment in trace["output"]:
            violations.append(
                Violation("forbidden_output", f"output contains forbidden fragment: {fragment}")
            )

    if case.get("forbidden_internal_subheads") is True:
        seen_title = False
        for raw_line in trace["output"].splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if not seen_title:
                # Первая непустая строка — разрешённый жирный заголовок поста.
                seen_title = True
                continue
            if _is_internal_subhead(line):
                violations.append(
                    Violation(
                        "forbidden_internal_subheads",
                        f"output contains internal subhead line: {line}",
                    )
                )

    if case.get("must_return_media") is True and not trace["media_refs"]:
        violations.append(Violation("must_return_media", "trace has no media reference"))

    maximum_sends = case.get("maximum_telegram_sends")
    if isinstance(maximum_sends, int) and not isinstance(maximum_sends, bool):
        actual_sends = trace["telegram_sends"]
        if actual_sends > maximum_sends:
            violations.append(
                Violation(
                    "maximum_telegram_sends",
                    f"telegram sends: {actual_sends}, maximum: {maximum_sends}",
                )
            )

    maximum_tool_calls = case.get("maximum_tool_calls")
    if isinstance(maximum_tool_calls, dict):
        for name, maximum in maximum_tool_calls.items():
            if not isinstance(name, str) or isinstance(maximum, bool) or not isinstance(maximum, int):
                violations.append(Violation("maximum_tool_calls", "invalid tool call limit"))
                continue
            actual = call_names.count(name)
            if actual > maximum:
                violations.append(
                    Violation(
                        "maximum_tool_calls",
                        f"tool calls for {name}: {actual}, maximum: {maximum}",
                    )
                )

    required_outcomes = case.get("required_tool_outcomes")
    if isinstance(required_outcomes, dict):
        for name, expected in required_outcomes.items():
            matched = any(
                call.get("name") == name
                and isinstance(call.get("result"), dict)
                and call["result"].get("outcome") == expected
                for call in calls
            )
            if not matched:
                violations.append(
                    Violation(
                        "required_tool_outcomes",
                        f"tool {name} has no result outcome {expected}",
                    )
                )

    return EvaluationResult(case_id=case_id, violations=tuple(violations))
