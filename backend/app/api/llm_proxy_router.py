"""OpenAI-совместимый эндпоинт прокси. Hermes: model.base_url = http://backend:8000/llmproxy/v1."""
from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from ..config import settings
from ..services.llm_proxy import proxy_chat, proxy_transcription

router = APIRouter(prefix="/llmproxy/v1", tags=["llm-proxy"])


@router.post("/chat/completions")
async def chat_completions(request: Request):
    raw = await request.body()
    if len(raw) > settings.proxy_max_body_bytes:
        raise HTTPException(status_code=413, detail="тело запроса слишком большое")
    try:
        body = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="тело запроса не является валидным JSON")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="тело запроса должно быть JSON-объектом")
    return await proxy_chat(body, request.headers.get("authorization", ""))


@router.post("/audio/transcriptions")
async def audio_transcriptions(
    request: Request,
    file: UploadFile = File(...),
    model: Annotated[str, Form()] = "",
):
    """STT-прокси для Hermes (stt.provider=openai → сюда). Форвардит аудио первому рабочему
    speech-провайдеру (модель/ключ диктует прокси, не клиент). Form-поле model используется только
    как alias физического агента; реальную модель определяет провайдер из админки."""
    audio = await file.read()
    if len(audio) > settings.proxy_audio_max_bytes:
        raise HTTPException(status_code=413, detail="аудио слишком большое")
    return await proxy_transcription(
        audio,
        file.filename or "audio.ogg",
        file.content_type or "application/octet-stream",
        model,
        request.headers.get("authorization", ""),
    )


@router.get("/models")
async def models():
    """Заглушка для клиентов, что дёргают /models. Реальную модель выбирает прокси на запросе."""
    return {
        "object": "list",
        "data": [
            {"id": "general", "object": "model", "owned_by": "tgchan"},
            {"id": "personal", "object": "model", "owned_by": "tgchan"},
            {"id": "editorial", "object": "model", "owned_by": "tgchan"},
        ],
    }
