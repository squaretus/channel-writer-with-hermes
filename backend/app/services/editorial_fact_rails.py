"""Narrow factual rails for release and availability status.

The editor still decides whether a story matters and how to frame it.  This module only
blocks a concrete contradiction that can be established from the agent's own evidence:
calling an AI model open/open-source while the cited material says its weights are still
scheduled for a future release.
"""

from __future__ import annotations

import re


_FUTURE_WEIGHTS_RE = re.compile(
    r"(?:"
    r"(?:full\s+)?(?:model\s+)?weights?\s+(?:will|shall|are\s+expected\s+to|are\s+set\s+to)\s+"
    r"(?:be\s+)?(?:released|published|opened|available)"
    r"|(?:вес\w*\s+модел\w*|полные\s+вес\w*|вес\w*)\s+"
    r"(?:буд\w*|планир\w*|обещ\w*)\s+(?:быть\s+)?(?:опублик\w*|открыт\w*|доступ\w*)"
    r")",
    re.IGNORECASE,
)

_COMPLETED_WEIGHTS_RE = re.compile(
    r"(?:"
    r"(?:full\s+)?(?:model\s+)?weights?\s+(?:are|is)\s+(?:now\s+)?"
    r"(?:available|released|published|open)"
    r"|(?:has|have)\s+(?:now\s+)?(?:released|published|opened)\s+(?:the\s+)?(?:model\s+)?weights?"
    r"|(?:вес\w*\s+модел\w*|полные\s+вес\w*|вес\w*)\s+"
    r"(?:уже\s+|теперь\s+)?(?:опубликован\w*|открыт\w*|доступн\w*)"
    r")",
    re.IGNORECASE,
)

_OPEN_MODEL_CLAIM_RE = re.compile(
    r"(?:"
    r"опенсорс(?:н\w*)?"
    r"|open[\s-]source"
    r"|open[\s-]weight"
    r"|открыт\w*\s+модел\w*"
    r"|вес\w*\s+(?:уже\s+|теперь\s+)?(?:опубликован\w*|открыт\w*|доступн\w*)"
    r")",
    re.IGNORECASE,
)


def _evidence_text(evidence: list[dict] | None) -> str:
    return "\n".join(
        f"{item.get('claim', '')}\n{item.get('support_quote', '')}"
        for item in (evidence or [])
    )


def validate_release_status(text: str, evidence: list[dict] | None) -> list[dict[str, str]]:
    """Reject a premature open-model claim when evidence schedules weights for later.

    API/product availability and weight availability are deliberately kept separate. If
    another evidence item explicitly says the weights are already available, the later
    release mention is treated as stale/contextual and does not block publication.
    """

    evidence_text = _evidence_text(evidence)
    future_weights = bool(_FUTURE_WEIGHTS_RE.search(evidence_text))
    completed_weights = bool(_COMPLETED_WEIGHTS_RE.search(evidence_text))
    claims_open_release = bool(_OPEN_MODEL_CLAIM_RE.search(text or ""))

    if not (future_weights and not completed_weights and claims_open_release):
        return []
    return [
        {
            "code": "premature_open_release_claim",
            "message": (
                "Текст называет модель открытой/опенсорс до подтверждённой публикации весов. "
                "Раздели доступность API и будущий релиз весов."
            ),
        }
    ]
