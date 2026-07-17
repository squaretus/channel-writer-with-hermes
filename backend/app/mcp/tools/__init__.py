"""Загрузка только модулей из серверного capability allowlist."""
from __future__ import annotations

import importlib


def load_tool_modules(names: tuple[str, ...]) -> None:
    for name in names:
        if not name or name.startswith("_") or "." in name:
            raise ValueError(f"invalid MCP tool module: {name!r}")
        importlib.import_module(f"{__name__}.{name}")
