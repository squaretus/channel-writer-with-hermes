"""One-shot generated illustrations backed by trusted database receipts."""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import os
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from uuid6 import uuid7

from app.config import settings


class ImageReceiptError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Reservation:
    created: bool
    receipt: Any


class ImageReceiptRepository(Protocol):
    async def reserve(
        self, *, run_id: uuid.UUID, prompt: str, aspect_ratio: str, provider: str, model: str
    ) -> Reservation: ...

    async def ready(self, receipt_id: uuid.UUID, *, content_hash: str, media_path: str) -> Any: ...

    async def failed(self, receipt_id: uuid.UUID, *, error: str) -> Any: ...


_ASPECT_RATIOS = {"1:1", "16:9", "9:16"}


def validate_request(prompt: str, aspect_ratio: str) -> None:
    if not isinstance(prompt, str) or not 40 <= len(prompt.strip()) <= 2000:
        raise ImageReceiptError("prompt length must be between 40 and 2000 characters")
    if aspect_ratio not in _ASPECT_RATIOS:
        raise ImageReceiptError("unsupported aspect ratio")


def image_extension(content: bytes) -> str:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    raise ImageReceiptError("unsupported image format")


def is_generated_path(media_path: str | None, generated_dir: str | Path) -> bool:
    if not media_path:
        return False
    try:
        Path(media_path).resolve(strict=False).relative_to(Path(generated_dir).resolve(strict=False))
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def _receipt_run_id(receipt: Any) -> uuid.UUID:
    return getattr(receipt, "editorial_run_id", getattr(receipt, "run_id", None))


def validate_ready_receipt(
    receipt: Any, *, run_id: uuid.UUID, image_ref: str, generated_dir: str | Path
) -> str:
    try:
        requested = uuid.UUID(str(image_ref))
    except (TypeError, ValueError) as exc:
        raise ImageReceiptError("invalid image receipt") from exc
    if receipt is None or getattr(receipt, "id", None) != requested:
        raise ImageReceiptError("image receipt not found")
    if _receipt_run_id(receipt) != run_id:
        raise ImageReceiptError("image receipt belongs to another run")
    if getattr(receipt, "status", "") != "ready":
        raise ImageReceiptError("image receipt is not ready")
    path = Path(str(getattr(receipt, "media_path", "")))
    root = Path(generated_dir).resolve(strict=False)
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(root)
    except (FileNotFoundError, OSError, RuntimeError, ValueError) as exc:
        raise ImageReceiptError("image receipt path is not trusted") from exc
    digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
    if digest != getattr(receipt, "content_hash", ""):
        raise ImageReceiptError("image receipt hash mismatch")
    return str(resolved)


def _result(receipt: Any) -> dict[str, Any]:
    return {
        "ok": getattr(receipt, "status", "") == "ready",
        "image_ref": str(receipt.id),
        "status": receipt.status,
        "aspect_ratio": getattr(receipt, "aspect_ratio", ""),
        "provider": getattr(receipt, "provider", ""),
        "model": getattr(receipt, "model", ""),
        "error": getattr(receipt, "error", ""),
    }


async def _save_image(content: bytes, root: Path, receipt_id: uuid.UUID) -> tuple[str, str]:
    if not content or len(content) > settings.editorial_image_max_bytes:
        raise ImageReceiptError("generated image exceeds size limit")
    extension = image_extension(content)
    root.mkdir(parents=True, exist_ok=True)

    def _write() -> str:
        descriptor, temporary = tempfile.mkstemp(prefix=".image-", dir=root)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            destination = root / f"{receipt_id}{extension}"
            os.replace(temporary, destination)
            return str(destination.resolve())
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    media_path = await asyncio.to_thread(_write)
    return media_path, hashlib.sha256(content).hexdigest()


async def _configured_provider(*, prompt: str, aspect_ratio: str) -> bytes:
    if not settings.editorial_image_api_url or not settings.editorial_image_api_key:
        raise ImageReceiptError("image generation unavailable")
    headers = {"Authorization": f"Bearer {settings.editorial_image_api_key}"}
    payload = {
        "model": settings.editorial_image_model,
        "prompt": prompt,
        "aspect_ratio": aspect_ratio,
        "response_format": "b64_json",
    }
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(settings.editorial_image_timeout, connect=10.0)
    ) as client:
        response = await client.post(settings.editorial_image_api_url, headers=headers, json=payload)
        response.raise_for_status()
        document = response.json()
    encoded = document.get("image_base64") if isinstance(document, dict) else None
    if not encoded and isinstance(document, dict):
        data = document.get("data")
        if isinstance(data, list) and data and isinstance(data[0], dict):
            encoded = data[0].get("b64_json")
    if not isinstance(encoded, str):
        raise ImageReceiptError("image provider returned no base64 image")
    try:
        return base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ImageReceiptError("image provider returned invalid base64") from exc


class SqlImageReceiptRepository:
    async def reserve(
        self, *, run_id: uuid.UUID, prompt: str, aspect_ratio: str, provider: str, model: str
    ) -> Reservation:
        from app.database import SessionLocal
        from app.models.editorial_image_receipt import EditorialImageReceipt
        from app.services.editorial_runs import get_open_run

        async with SessionLocal() as session:
            run = await get_open_run(session, run_id)
            if run is None:
                raise ImageReceiptError("editorial run is missing or closed")
            existing = (
                await session.execute(
                    select(EditorialImageReceipt).where(
                        EditorialImageReceipt.editorial_run_id == run_id
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return Reservation(created=False, receipt=existing)
            receipt = EditorialImageReceipt(
                id=uuid7(),
                editorial_run_id=run_id,
                status="generating",
                prompt=prompt,
                prompt_hash=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                aspect_ratio=aspect_ratio,
                provider=provider,
                model=model,
            )
            session.add(receipt)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                existing = (
                    await session.execute(
                        select(EditorialImageReceipt).where(
                            EditorialImageReceipt.editorial_run_id == run_id
                        )
                    )
                ).scalar_one()
                return Reservation(created=False, receipt=existing)
            await session.refresh(receipt)
            return Reservation(created=True, receipt=receipt)

    async def ready(self, receipt_id: uuid.UUID, *, content_hash: str, media_path: str) -> Any:
        from app.database import SessionLocal
        from app.models.editorial_image_receipt import EditorialImageReceipt

        async with SessionLocal() as session:
            receipt = await session.get(EditorialImageReceipt, receipt_id)
            if receipt is None:
                raise ImageReceiptError("reserved image receipt disappeared")
            receipt.status = "ready"
            receipt.content_hash = content_hash
            receipt.media_path = media_path
            receipt.completed_at = datetime.now(timezone.utc)
            await session.commit()
            await session.refresh(receipt)
            return receipt

    async def failed(self, receipt_id: uuid.UUID, *, error: str) -> Any:
        from app.database import SessionLocal
        from app.models.editorial_image_receipt import EditorialImageReceipt

        async with SessionLocal() as session:
            receipt = await session.get(EditorialImageReceipt, receipt_id)
            if receipt is None:
                raise ImageReceiptError("reserved image receipt disappeared")
            receipt.status = "failed"
            receipt.error = error[:2000]
            receipt.completed_at = datetime.now(timezone.utc)
            await session.commit()
            await session.refresh(receipt)
            return receipt


async def generate_for_run(
    *,
    run_id: uuid.UUID | str,
    prompt: str,
    aspect_ratio: str,
    repository: ImageReceiptRepository | None = None,
    provider_call: Callable[..., Awaitable[bytes]] | None = None,
    generated_dir: str | Path | None = None,
) -> dict[str, Any]:
    validate_request(prompt, aspect_ratio)
    try:
        parsed_run_id = run_id if isinstance(run_id, uuid.UUID) else uuid.UUID(str(run_id))
    except (TypeError, ValueError) as exc:
        raise ImageReceiptError("invalid editorial run id") from exc
    repository = repository or SqlImageReceiptRepository()
    provider_call = provider_call or _configured_provider
    root = Path(generated_dir or settings.editorial_generated_media_dir)
    reservation = await repository.reserve(
        run_id=parsed_run_id,
        prompt=prompt.strip(),
        aspect_ratio=aspect_ratio,
        provider=settings.editorial_image_provider,
        model=settings.editorial_image_model,
    )
    if not reservation.created:
        return _result(reservation.receipt)
    try:
        content = await provider_call(prompt=prompt.strip(), aspect_ratio=aspect_ratio)
        media_path, content_hash = await _save_image(content, root, reservation.receipt.id)
        receipt = await repository.ready(
            reservation.receipt.id, content_hash=content_hash, media_path=media_path
        )
    except Exception as exc:  # noqa: BLE001 — failure is persisted and consumes the slot attempt
        receipt = await repository.failed(reservation.receipt.id, error=str(exc))
    return _result(receipt)


async def resolve_image_ref(session, *, run_id: uuid.UUID, image_ref: str) -> tuple[str, dict]:
    from app.models.editorial_image_receipt import EditorialImageReceipt

    try:
        receipt_id = uuid.UUID(str(image_ref))
    except (TypeError, ValueError) as exc:
        raise ImageReceiptError("invalid image receipt") from exc
    receipt = await session.get(EditorialImageReceipt, receipt_id)
    path = validate_ready_receipt(
        receipt,
        run_id=run_id,
        image_ref=image_ref,
        generated_dir=settings.editorial_generated_media_dir,
    )
    return path, {
        "image_ref": str(receipt.id),
        "provider": receipt.provider,
        "model": receipt.model,
        "content_hash": receipt.content_hash,
        "aspect_ratio": receipt.aspect_ratio,
    }
