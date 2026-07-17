"""CLI для детерминированной проверки Hermes traces по YAML cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import yaml

if __package__:
    from .assertions import evaluate_case
    from .contracts import TraceContractError
else:  # `python hermes/evals/runner.py ...`
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from hermes.evals.assertions import evaluate_case
    from hermes.evals.contracts import TraceContractError


class EvalInputError(ValueError):
    """Cases/traces имеют неполную или неоднозначную форму."""


def _case_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if path.is_dir():
        return sorted((*path.glob("*.yaml"), *path.glob("*.yml")))
    raise EvalInputError(f"cases path does not exist: {path}")


def load_cases(path: Path) -> tuple[list[dict[str, Any]], str]:
    files = _case_files(path)
    if not files:
        raise EvalInputError(f"no YAML case files found: {path}")

    digest = hashlib.sha256()
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    for file_path in files:
        raw = file_path.read_bytes()
        digest.update(file_path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(raw)
        try:
            document = yaml.safe_load(raw) or {}
        except yaml.YAMLError as exc:
            raise EvalInputError(f"invalid YAML in {file_path}: {exc}") from exc
        file_cases = document.get("cases") if isinstance(document, dict) else None
        if not isinstance(file_cases, list):
            raise EvalInputError(f"{file_path} must contain a cases list")
        for case in file_cases:
            if not isinstance(case, dict):
                raise EvalInputError(f"case in {file_path} must be an object")
            case_id = case.get("id")
            if not isinstance(case_id, str) or not case_id.strip():
                raise EvalInputError(f"case in {file_path} has no non-empty id")
            if case_id in seen:
                raise EvalInputError(f"duplicate case id: {case_id}")
            seen.add(case_id)
            cases.append(case)
    return cases, digest.hexdigest()


def load_trace(path: Path, case_id: str) -> dict[str, Any]:
    trace_path = path / f"{case_id}.json"
    if not trace_path.is_file():
        raise EvalInputError(f"missing trace for case {case_id}: {trace_path}")
    try:
        trace = json.loads(trace_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise EvalInputError(f"invalid trace {trace_path}: {exc}") from exc
    if not isinstance(trace, dict):
        raise EvalInputError(f"trace {trace_path} must be an object")
    trace_case_id = trace.get("case_id")
    if trace_case_id not in (None, case_id):
        raise EvalInputError(
            f"trace case_id mismatch: expected {case_id}, received {trace_case_id}"
        )
    return trace


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", required=True, type=Path)
    parser.add_argument("--traces", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--case", dest="case_id")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        cases, revision = load_cases(args.cases)
        if args.case_id:
            cases = [case for case in cases if case["id"] == args.case_id]
            if not cases:
                raise EvalInputError(f"unknown case id: {args.case_id}")

        results = []
        for case in cases:
            trace = load_trace(args.traces, case["id"])
            try:
                result = evaluate_case(case, trace)
            except TraceContractError as exc:
                raise EvalInputError(f"invalid trace for {case['id']}: {exc}") from exc
            results.append(result.as_dict())
    except EvalInputError as exc:
        print(f"eval input error: {exc}", file=sys.stderr)
        return 2

    passed = sum(1 for result in results if result["passed"])
    failed = len(results) - passed
    report = {
        "revision": revision,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "totals": {"passed": passed, "failed": failed, "total": len(results)},
        "results": results,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
