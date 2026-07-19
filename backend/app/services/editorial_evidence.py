"""Снапшот прочитанной страницы для квитанции read_url (research_reads.content_snapshot)."""

from __future__ import annotations

import hashlib

_SNAPSHOT_CAP = 6000


def _norm(text: str) -> str:
    return " ".join((text or "").split())


def snapshot_text(text: str) -> tuple[str, str]:
    snapshot = _norm(text)[:_SNAPSHOT_CAP].rstrip()
    return snapshot, hashlib.sha256(snapshot.encode("utf-8")).hexdigest()
