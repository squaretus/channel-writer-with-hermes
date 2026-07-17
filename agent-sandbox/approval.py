"""Offline verification and persistent replay protection for owner approvals."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def canonical_payload(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def payload_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_payload(payload).encode("utf-8")).hexdigest()


def _decode(value: str) -> bytes:
    try:
        return base64.b64decode(
            value + "=" * (-len(value) % 4), altchars=b"-_", validate=True
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid approval token encoding") from exc


def verify_approval(
    token: str,
    *,
    operation: str,
    payload: dict[str, Any],
    secret: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    if len(secret) < 32 or secret.upper().startswith("CHANGE_ME"):
        raise ValueError("invalid sandbox approval secret")
    try:
        encoded, encoded_signature = token.split(".", 1)
    except ValueError as exc:
        raise ValueError("invalid approval token encoding") from exc
    expected = hmac.new(secret.encode(), encoded.encode("ascii"), hashlib.sha256).digest()
    if not hmac.compare_digest(_decode(encoded_signature), expected):
        raise ValueError("invalid approval token signature")
    try:
        claims = json.loads(_decode(encoded))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("invalid approval token payload") from exc
    if not isinstance(claims, dict) or claims.get("v") != 1:
        raise ValueError("invalid approval token version")
    if claims.get("operation") != operation:
        raise ValueError("approval token operation mismatch")
    if claims.get("payload_hash") != payload_hash(payload):
        raise ValueError("approval token payload mismatch")
    current = now or datetime.now(timezone.utc)
    if int(current.timestamp()) >= int(claims.get("exp", 0)):
        raise ValueError("approval token expired")
    if not claims.get("jti"):
        raise ValueError("invalid approval token id")
    return claims


class ApprovalLedger:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS consumed (jti TEXT PRIMARY KEY, used_at TEXT NOT NULL)"
            )

    def consume(self, jti: str) -> None:
        try:
            with sqlite3.connect(self.path) as db:
                db.execute(
                    "INSERT INTO consumed(jti, used_at) VALUES (?, ?)",
                    (jti, datetime.now(timezone.utc).isoformat()),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("approval token already used") from exc
