"""OpenAI-совместимый эндпоинт прокси. Hermes: model.base_url = http://backend:8000/llmproxy/v1."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request

from ..config import settings
from ..services.llm_proxy import proxy_chat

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
    return await proxy_chat(body)


@router.get("/models")
async def models():
    """Заглушка для клиентов, что дёргают /models. Реальную модель выбирает прокси на запросе."""
    return {"object": "list", "data": [{"id": "router", "object": "model", "owned_by": "tgchan"}]}
