"""Проверяемая связь утверждение → прочитанный source snapshot."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from typing import Any, Mapping

from sqlalchemy.ext.asyncio import AsyncSession


_SNAPSHOT_CAP = 6000
_MIN_ITEMS = 2
_MAX_ITEMS = 6


def _norm(text: str) -> str:
    return " ".join((text or "").split())


def snapshot_text(text: str) -> tuple[str, str]:
    snapshot = _norm(text)[:_SNAPSHOT_CAP].rstrip()
    return snapshot, hashlib.sha256(snapshot.encode("utf-8")).hexdigest()


@dataclass
class EvidenceValidation:
    evidence: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and _MIN_ITEMS <= len(self.evidence) <= _MAX_ITEMS


def validate_evidence_items(
    items: list[dict], receipts: Mapping[str, Any]
) -> EvidenceValidation:
    result = EvidenceValidation()
    if not (_MIN_ITEMS <= len(items or []) <= _MAX_ITEMS):
        result.errors.append({"code": "invalid_evidence_count", "min": _MIN_ITEMS, "max": _MAX_ITEMS})
    for index, item in enumerate(items or []):
        claim = _norm(str(item.get("claim") or ""))
        ref = str(item.get("research_ref") or "")
        quote = _norm(str(item.get("support_quote") or ""))
        receipt = receipts.get(ref)
        if not claim or len(claim) > 500:
            result.errors.append({"code": "invalid_claim", "index": index})
            continue
        if receipt is None:
            result.errors.append({"code": "unknown_evidence_ref", "index": index, "ref": ref})
            continue
        if not (20 <= len(quote) <= 500):
            result.errors.append({"code": "invalid_support_quote", "index": index, "ref": ref})
            continue
        snapshot = _norm(str(getattr(receipt, "content_snapshot", "") or ""))
        if quote.casefold() not in snapshot.casefold():
            result.errors.append({"code": "quote_not_in_snapshot", "index": index, "ref": ref})
            continue
        result.evidence.append(
            {
                "claim": claim,
                "research_ref": ref,
                "support_quote": quote,
                "content_hash": str(getattr(receipt, "content_hash", "") or ""),
            }
        )
    if (
        not result.errors
        and result.evidence
        and len({item["research_ref"] for item in result.evidence}) < 2
    ):
        result.errors.append({"code": "insufficient_evidence_diversity", "min_sources": 2})
    return result


async def load_receipts(session: AsyncSession, refs: list[str]) -> dict[str, Any]:
    from app.models.research_read import ResearchRead

    out: dict[str, Any] = {}
    for raw in refs or []:
        try:
            ref = uuid.UUID(str(raw))
        except (TypeError, ValueError):
            continue
        receipt = await session.get(ResearchRead, ref)
        if receipt is not None:
            out[str(ref)] = receipt
    return out
