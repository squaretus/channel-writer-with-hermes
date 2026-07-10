"""Objective post text linting for machine artifacts.

This module intentionally does not judge editorial taste. It only catches objective
Unicode artifacts that should never appear accidentally in Russian Telegram posts.
"""
from __future__ import annotations

import re


_CJK_RE = re.compile(
    "["
    "㐀-䶿"
    "一-鿿"
    "豈-﫿"
    "぀-ゟ"
    "゠-ヿ"
    "가-힯"
    "]+"
)


def lint_post_text(text: str) -> list[dict[str, str]]:
    """Return warnings for objective Unicode artifacts in post text.

    The lint is intentionally narrow. English model/product names, URLs, and
    editorial phrases are allowed. CJK characters are flagged because they are
    almost always accidental corruption in this Russian-language channel.
    """
    found: list[str] = []
    seen: set[str] = set()
    for match in _CJK_RE.finditer(text or ""):
        value = match.group(0)
        if value not in seen:
            seen.add(value)
            found.append(value)
    if not found:
        return []
    return [
        {
            "code": "cjk_characters",
            "message": f"В тексте есть CJK-символы: {', '.join(found)}",
        }
    ]
