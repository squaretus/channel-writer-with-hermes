"""Owner-approved one-shot tokens for exact workspace side effects."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workspace_approval import WorkspaceApproval


TOKEN_VERSION = 1
ALLOWED_OPERATIONS = frozenset({"workspace_write", "workspace_delete", "workspace_exec"})
OPERATION_LABELS = {
    "workspace_exec": "выполнить команду",
    "workspace_write": "перезаписать файл",
    "workspace_delete": "удалить файл или каталог",
}
APPROVE_LABEL = "Разрешить один раз"
DENY_LABEL = "Отклонить"


def validate_approval_secret(secret: str) -> str:
    if len(secret) < 32:
        raise ValueError("SANDBOX_APPROVAL_SECRET must contain at least 32 characters")
    if secret.upper().startswith("CHANGE_ME"):
        raise ValueError("SANDBOX_APPROVAL_SECRET must not be a placeholder")
    return secret


def canonical_payload(payload: dict[str, Any]) -> str:
    if not isinstance(payload, dict):
        raise ValueError("approval payload must be an object")
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def payload_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_payload(payload).encode("utf-8")).hexdigest()


def approval_clarify_payload(approval: WorkspaceApproval) -> dict[str, Any]:
    """Structured prompt for Hermes clarify; Telegram renders it as inline buttons."""
    operation = OPERATION_LABELS.get(approval.operation, approval.operation)
    summary = (approval.summary or "").strip() or "без пояснения агента"
    payload = json.dumps(
        approval.payload,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
        allow_nan=False,
    )
    if len(payload) > 1500:
        payload = payload[:1500].rstrip() + "\n..."
    question = (
        "Подтвердить одноразовое workspace-действие?\n\n"
        f"Действие: {operation}\n"
        f"Пояснение: {summary}\n"
        f"approval_id: {approval.id}\n"
        f"payload_hash: {approval.payload_hash}\n\n"
        f"Аргументы:\n```json\n{payload}\n```"
    )
    return {
        "question": question,
        "choices": [APPROVE_LABEL, DENY_LABEL],
        "approve_label": APPROVE_LABEL,
        "deny_label": DENY_LABEL,
    }


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    try:
        return base64.b64decode(
            value + "=" * (-len(value) % 4), altchars=b"-_", validate=True
        )
    except (ValueError, TypeError) as exc:
        raise ValueError("invalid approval token encoding") from exc


def sign_token(
    *,
    approval_id: str,
    operation: str,
    payload_digest: str,
    expires_at: datetime,
    secret: str,
) -> str:
    validate_approval_secret(secret)
    if operation not in ALLOWED_OPERATIONS:
        raise ValueError("unsupported approval operation")
    if len(payload_digest) != 64:
        raise ValueError("invalid approval payload hash")
    if expires_at.tzinfo is None:
        raise ValueError("approval expiry must be timezone-aware")
    claims = {
        "v": TOKEN_VERSION,
        "jti": str(approval_id),
        "operation": operation,
        "payload_hash": payload_digest,
        "exp": int(expires_at.timestamp()),
    }
    encoded = _b64encode(
        json.dumps(claims, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    signature = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded}.{_b64encode(signature)}"


def verify_token(
    token: str,
    *,
    operation: str,
    payload_digest: str,
    secret: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    validate_approval_secret(secret)
    try:
        encoded, encoded_signature = token.split(".", 1)
    except ValueError as exc:
        raise ValueError("invalid approval token encoding") from exc
    signature = _b64decode(encoded_signature)
    expected = hmac.new(
        secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256
    ).digest()
    if not hmac.compare_digest(signature, expected):
        raise ValueError("invalid approval token signature")
    try:
        claims = json.loads(_b64decode(encoded))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("invalid approval token payload") from exc
    if not isinstance(claims, dict) or claims.get("v") != TOKEN_VERSION:
        raise ValueError("invalid approval token version")
    if claims.get("operation") != operation:
        raise ValueError("approval token operation mismatch")
    if claims.get("payload_hash") != payload_digest:
        raise ValueError("approval token payload mismatch")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    try:
        expires = int(claims["exp"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("invalid approval token expiry") from exc
    if int(current.timestamp()) >= expires:
        raise ValueError("approval token expired")
    if not claims.get("jti"):
        raise ValueError("invalid approval token id")
    return claims


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def request_approval(
    session: AsyncSession,
    *,
    operation: str,
    payload: dict[str, Any],
    summary: str = "",
) -> WorkspaceApproval:
    if operation not in ALLOWED_OPERATIONS:
        raise ValueError("unsupported approval operation")
    digest = payload_hash(payload)
    now = _now()
    existing = (
        await session.execute(
            select(WorkspaceApproval)
            .where(
                WorkspaceApproval.operation == operation,
                WorkspaceApproval.payload_hash == digest,
                WorkspaceApproval.status == "pending",
                WorkspaceApproval.expires_at > now,
            )
            .order_by(WorkspaceApproval.requested_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    approval = WorkspaceApproval(
        operation=operation,
        payload=payload,
        payload_hash=digest,
        summary=(summary or "").strip()[:1000],
        status="pending",
        expires_at=now + timedelta(hours=1),
    )
    session.add(approval)
    await session.commit()
    await session.refresh(approval)
    return approval


async def get_approval(
    session: AsyncSession, approval_id: str | uuid.UUID
) -> WorkspaceApproval | None:
    try:
        parsed = approval_id if isinstance(approval_id, uuid.UUID) else uuid.UUID(str(approval_id))
    except (TypeError, ValueError):
        return None
    approval = await session.get(WorkspaceApproval, parsed)
    if approval is not None and approval.status in {"pending", "approved"}:
        if approval.expires_at <= _now():
            approval.status = "expired"
            await session.commit()
            await session.refresh(approval)
    return approval


async def decide_approval(
    session: AsyncSession,
    approval: WorkspaceApproval,
    *,
    approved: bool,
    reason: str = "",
) -> WorkspaceApproval:
    if approval.status != "pending":
        raise ValueError("approval request is no longer pending")
    now = _now()
    if approval.expires_at <= now:
        approval.status = "expired"
        await session.commit()
        raise ValueError("approval request expired")
    approval.status = "approved" if approved else "denied"
    approval.decision_reason = (reason or "").strip()[:1000]
    approval.decided_at = now
    if approved:
        approval.expires_at = now + timedelta(minutes=15)
    await session.commit()
    await session.refresh(approval)
    return approval


async def list_approvals(
    session: AsyncSession, *, limit: int = 100, status: str | None = None
) -> list[WorkspaceApproval]:
    query = select(WorkspaceApproval)
    if status:
        query = query.where(WorkspaceApproval.status == status)
    query = query.order_by(WorkspaceApproval.requested_at.desc()).limit(limit)
    return list((await session.execute(query)).scalars().all())


def issue_token(approval: WorkspaceApproval, *, secret: str) -> str:
    if approval.status != "approved":
        raise ValueError("approval request has not been approved")
    if approval.expires_at <= _now():
        raise ValueError("approval request expired")
    return sign_token(
        approval_id=str(approval.id),
        operation=approval.operation,
        payload_digest=approval.payload_hash,
        expires_at=approval.expires_at,
        secret=secret,
    )
