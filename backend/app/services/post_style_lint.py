"""Objective post text checks for machine artifacts and channel language.

This module intentionally does not judge editorial taste. It only catches objective
failures that should never appear accidentally in Russian Telegram posts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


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


_MIN_CHARS = 900
_MAX_CHARS = 3200
_TELEGRAM_LIMIT = 4096
# Пол против мусора: ниже этого — не «короткий пост», а обрывок/сбой генерации. Единственный
# порог длины, который БЛОКИРУЕТ; 900/3200 остаются ориентирами-warning'ами для агента.
_BROKEN_CHARS = 300

# Видимые редакционные каркасы: запрещены как строки-заголовки (не как слова в предложении).
_SCAFFOLD_LABELS = [
    "что произошло",
    "почему это важно",
    "почему важно",
    "что внутри",
    "контекст",
    "что дальше",
    "вывод",
    "внутренний редакторский каркас",
]
_SCAFFOLD_RE = [
    re.compile(r"(?mi)^[\s>*_#]*" + re.escape(label) + r"\s*[:：]?\s*\*{0,2}\s*$")
    for label in _SCAFFOLD_LABELS
]


@dataclass
class AutopostValidation:
    errors: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]


def validate_autopost(
    text: str,
    sources: list[dict] | None = None,
    *,
    min_chars: int = _MIN_CHARS,
    max_chars: int = _MAX_CHARS,
    require_two_domains: bool = True,
) -> AutopostValidation:
    """Рельсы автономного поста. Блокируют ТОЛЬКО объективно сломанное (не по-русски, битый юникод,
    обрывок, превышение лимита Telegram) и нарушение источников (Telegram как источник, менее двух
    доменов). Длина, структура, каркас и оформление — редакторские решения агента: они возвращаются
    warnings'ами, и что с ними делать, решает он. Пороги-ориентиры — параметры (rollout-флаги)."""
    from app.services.research_sources import distinct_domains, render_source_footer
    from app.telegram.normalize import is_telegram_url

    result = AutopostValidation()
    body = (text or "").strip()

    for err in validate_post_language(body):
        result.errors.append(err)
    for warn in lint_post_text(body):
        result.errors.append({"code": "broken_unicode", "message": warn["message"]})

    # Длина/структура/каркас — РЕДАКТОРСКИЕ решения агента, а не рельсы. Возвращаем как warnings:
    # он их видит и решает сам. Блокирует только объективно сломанный выход (см. _BROKEN_CHARS).
    length = len(body)
    if length < _BROKEN_CHARS:
        result.errors.append(
            {"code": "broken_output", "message": f"менее {_BROKEN_CHARS} знаков — это не пост, а обрывок"}
        )
    elif length < min_chars:
        result.warnings.append({"code": "too_short", "message": f"менее {min_chars} знаков"})
    elif length > max_chars:
        result.warnings.append({"code": "too_long", "message": f"более {max_chars} знаков"})

    if len(_paragraphs(body)) < 3:
        result.warnings.append({"code": "too_few_paragraphs", "message": "менее 3 смысловых абзацев"})

    for rx in _SCAFFOLD_RE:
        if rx.search(body):
            result.warnings.append({"code": "visible_scaffold", "message": "видимый редакционный каркас"})
            break

    srcs = [s for s in (sources or []) if s.get("url")]
    if any(is_telegram_url(s.get("url")) for s in srcs):
        result.errors.append({"code": "telegram_source", "message": "Telegram-URL среди источников"})
    if require_two_domains and len(distinct_domains(srcs)) < 2:
        result.errors.append({"code": "insufficient_source_domains", "message": "менее двух внешних доменов"})

    if len(re.findall(r"\*\*.+?\*\*", body)) > 3:
        result.warnings.append({"code": "too_many_bold", "message": "более трёх жирных фрагментов"})
    if len(re.findall(r"(?m)^>\s", body)) > 2:
        result.warnings.append({"code": "too_many_quotes", "message": "более двух цитатных блоков"})

    if srcs:
        full = body.rstrip() + "\n\n" + render_source_footer(srcs)
        if len(full) > _TELEGRAM_LIMIT:
            result.errors.append({"code": "over_telegram_limit", "message": "текст с footer превышает лимит Telegram"})

    return result
