"""OpenAI-совместимый эндпоинт прокси. Hermes: model.base_url = http://backend:8000/llmproxy/v1."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..llm_proxy import proxy_chat

router = APIRouter(prefix="/llmproxy/v1", tags=["llm-proxy"])


@router.post("/chat/completions")
async def chat_completions(request: Request):
    body = await request.json()
    return await proxy_chat(body)


@router.get("/models")
async def models():
    """Заглушка для клиентов, что дёргают /models. Реальную модель выбирает прокси на запросе."""
    return {"object": "list", "data": [{"id": "router", "object": "model", "owned_by": "tgchan"}]}
