"""Server-side bridge к Runs API физически отдельного editorial Hermes."""

from __future__ import annotations

import uuid
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.editorial_agent_request import EditorialAgentRequest
from app.services.editorial_control import get_control
from app.services.editorial_capabilities import repo_managed_editorial_skills


_TERMINAL = {"completed", "failed", "cancelled"}
_SKILL_NAME = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}$")


class EditorialDisabledError(RuntimeError):
    pass


def validate_editorial_skill(skill: str | None, *, mode: str | None = None) -> str | None:
    value = (skill or "").strip()
    if not value:
        return None
    if not _SKILL_NAME.fullmatch(value):
        raise ValueError("invalid editorial skill name")
    available = {item["name"]: item for item in repo_managed_editorial_skills()}
    selected = available.get(value)
    if selected is None:
        raise ValueError(f"editorial skill must be repo-managed: {value}")
    if mode is not None and mode not in selected.get("delegation_modes", []):
        raise ValueError(f"editorial skill {value} is not available in mode {mode}")
    return value


def trusted_instructions(mode: str, *, skill: str | None = None) -> str:
    skill_clause = (
        f" Используй repo-managed skill `{skill}` как основной рабочий процесс."
        if skill else " Сам выбери подходящий доступный skill."
    )
    if mode == "research":
        return (
            "Ты работаешь как отдельный редактор-исследователь по запросу личного ассистента. "
            "Проверь задачу по нескольким надёжным внешним источникам, отдели факты от выводов, "
            f"верни содержательный результат со ссылками. Не публикуй ничего в канал.{skill_clause}"
        )
    if mode == "draft":
        return (
            "Ты работаешь как отдельный редактор по запросу личного ассистента. Исследуй тему и "
            "подготовь сильный черновик канального поста; при необходимости сохрани черновик. "
            f"Не публикуй ничего в канал.{skill_clause}"
        )
    if mode == "task":
        return (
            "Ты специализированный агент, выполняющий задачу по поручению личного Hermes-оркестратора. "
            "Используй свои доступные skills и инструменты, доведи задачу до проверяемого результата и "
            "верни результат оркестратору. Не публикуй ничего в канал и не обходи подтверждения владельца."
            f"{skill_clause}"
        )
    raise ValueError("mode must be research, draft or task")


def map_run_status(status: str) -> str:
    mapping = {
        "started": "running",
        "queued": "running",
        "running": "running",
        "stopping": "running",
        "completed": "completed",
        "failed": "failed",
        "cancelled": "cancelled",
    }
    return mapping.get(status, "failed")


class HermesEditorialClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if len(api_key) < 20:
            raise ValueError("EDITORIAL_HERMES_API_KEY must contain at least 20 characters")
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._client = client

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"}

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict:
        owned = self._client is None
        client = self._client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.editorial_hermes_api_timeout, connect=10.0)
        )
        try:
            response = await client.request(
                method, f"{self._base_url}{path}", headers=self._headers(), **kwargs
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError("Hermes API returned a non-object response")
            return data
        finally:
            if owned:
                await client.aclose()

    async def start_run(
        self, *, request_id: str, instruction: str, mode: str, skill: str | None = None
    ) -> dict:
        headers = {**self._headers(), "Idempotency-Key": request_id}
        payload = {
            "input": instruction,
            "instructions": trusted_instructions(mode, skill=skill),
            "session_id": f"supervisor-{request_id}",
            "model": "editorial",
        }
        owned = self._client is None
        client = self._client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.editorial_hermes_api_timeout, connect=10.0)
        )
        try:
            response = await client.post(
                f"{self._base_url}/v1/runs", headers=headers, json=payload
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or not data.get("run_id"):
                raise ValueError("Hermes API did not return run_id")
            return data
        finally:
            if owned:
                await client.aclose()

    async def get_run(self, run_id: str) -> dict:
        return await self._request("GET", f"/v1/runs/{run_id}")


def configured_client() -> HermesEditorialClient:
    return HermesEditorialClient(settings.editorial_hermes_api_url, settings.editorial_hermes_api_key)


async def submit_request(
    session: AsyncSession, *, instruction: str, mode: str, skill: str | None = None
) -> EditorialAgentRequest:
    control = await get_control(session)
    if not control.enabled:
        raise EditorialDisabledError(control.reason or "отключён владельцем")
    validated_skill = validate_editorial_skill(skill, mode=mode)
    trusted_instructions(mode, skill=validated_skill)  # fail before insert
    request = EditorialAgentRequest(
        mode=mode, instruction=instruction.strip(), skill=validated_skill or "", status="queued"
    )
    session.add(request)
    await session.commit()
    await session.refresh(request)
    try:
        result = await configured_client().start_run(
            request_id=str(request.id), instruction=request.instruction, mode=request.mode,
            skill=request.skill or None,
        )
        request.hermes_run_id = str(result["run_id"])
        request.status = map_run_status(str(result.get("status", "started")))
        if request.status == "failed":
            request.error = f"unexpected Hermes status: {result.get('status')}"
    except Exception as exc:  # noqa: BLE001 — ошибка должна сохраниться в аудите
        request.status = "failed"
        request.error = str(exc)[:2000]
        request.completed_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(request)
    return request


async def refresh_request(
    session: AsyncSession, request: EditorialAgentRequest
) -> EditorialAgentRequest:
    if request.status in _TERMINAL or not request.hermes_run_id:
        return request
    try:
        data = await configured_client().get_run(request.hermes_run_id)
        request.status = map_run_status(str(data.get("status", "")))
        request.result = str(data.get("output") or "")
        request.usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        if request.status == "failed":
            request.error = str(data.get("error") or "Hermes run failed")[:2000]
        if request.status in _TERMINAL:
            request.completed_at = datetime.now(timezone.utc)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            request.status = "failed"
            request.completed_at = datetime.now(timezone.utc)
            request.error = "upstream run больше не хранится; результат не был reconciled вовремя"
        else:
            request.error = f"status refresh failed: HTTP {exc.response.status_code}"[:2000]
    except Exception as exc:  # noqa: BLE001
        request.error = f"status refresh failed: {exc}"[:2000]
    await session.commit()
    await session.refresh(request)
    return request


async def get_request(session: AsyncSession, request_id: str) -> EditorialAgentRequest | None:
    try:
        parsed = uuid.UUID(request_id)
    except ValueError:
        return None
    return await session.get(EditorialAgentRequest, parsed)
