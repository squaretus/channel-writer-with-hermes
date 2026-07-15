"""Objective post text checks for machine artifacts and channel language.

This module intentionally does not judge editorial taste. It only catches objective
failures that should never appear accidentally in Russian Telegram posts.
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
_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
_MIN_CYRILLIC_SHARE = 0.30


def validate_post_language(text: str) -> list[dict[str, str]]:
    """Reject text that is not substantially Russian without policing loanwords.

    Product names, people, URLs and short English terms remain valid inside a Russian
    post. The deliberately low threshold only blocks obvious wrong-language output.
    """
    letters = [char for char in (text or "") if char.isalpha()]
    cyrillic_count = len(_CYRILLIC_RE.findall(text or ""))
    cyrillic_share = cyrillic_count / len(letters) if letters else 0.0
    if cyrillic_count and cyrillic_share >= _MIN_CYRILLIC_SHARE:
        return []
    return [
        {
            "code": "non_russian_text",
            "message": "Черновик должен быть написан по-русски",
        }
    ]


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
