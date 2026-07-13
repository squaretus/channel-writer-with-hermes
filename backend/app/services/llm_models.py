"""Листинг ЧАТ-моделей провайдера per-type — без ORM-объекта, чтобы переиспользовать и в форме
добавления (POST /admin/llm-provider-types/{type}/models — ДО сохранения провайдера).

Только модели, годные для chat/completions с tools; не-чатовые (эмбеддинги/tts/whisper/
deep-research/картинки/модерация) отсеиваются — иначе выбор такой модели даёт 400.
"""
from __future__ import annotations

import httpx

from .provider_types import auth_headers

_NONCHAT = ("embed", "whisper", "tts", "guard", "safeguard", "moderation", "deep-research",
            "imagen", "rerank", "veo", "lyria", "native-audio", "-image", "-ocr", "compound",
            "robotics", "gemma-3n", "learnlm")


def _is_chat(mid: str) -> bool:
    m = mid.lower()
    return not any(x in m for x in _NONCHAT)


_EMBEDDING = ("embed", "text-embedding", "bge", "arctic-embed", "gte-", "e5-",
              "voyage", "jina-embed", "rerank")


def _is_embedding(mid: str) -> bool:
    m = mid.lower()
    return any(x in m for x in _EMBEDDING)


_SPEECH = ("whisper", "distil-whisper", "transcribe")


def _is_speech(mid: str) -> bool:
    m = mid.lower()
    return any(x in m for x in _SPEECH)


def _pricing_free(m: dict, mid: str) -> bool:
    """free по OpenRouter-стилю: :free-суффикс ИЛИ нулевая цена prompt+completion."""
    pr = m.get("pricing") or {}
    return mid.endswith(":free") \
        or (str(pr.get("prompt", "0")) in ("0", "0.0") and str(pr.get("completion", "0")) in ("0", "0.0"))


_OLLAMA_CLOUD_FREE = frozenset({
    "devstral-2:123b", "devstral-small-2:24b",
    "gemma3:4b", "gemma3:12b", "gemma3:27b", "gemma4:31b",
    "glm-4.7", "gpt-oss:20b", "gpt-oss:120b",
    "minimax-m2.1", "qwen3-coder-next",
})


async def list_models(
    client: httpx.AsyncClient, *, kind: str, base_url: str, api_key: str, category: str = "chat"
) -> list[dict]:
    """Модели провайдера с пометкой free. category='chat' (дефолт) — чат-модели, поведение без
    изменений; 'embedding' — эмбеддинг-модели. kind = provider_type из реестра; ollama идёт
    generic-веткой без Authorization (auth_headers сам не ставит заголовок при пустом ключе)."""
    want_embed = category == "embedding"
    want_speech = category == "speech"
    if kind == "gemini":
        if want_speech:
            return []
        base = base_url.rstrip("/")
        base = base[:-len("/openai")] if base.endswith("/openai") else base
        r = await client.get(base + "/models", params={"pageSize": 1000},
                             headers={"x-goog-api-key": api_key})
        method = "embedContent" if want_embed else "generateContent"
        out = []
        for m in r.json().get("models", []):
            if method not in (m.get("supportedGenerationMethods") or []):
                continue
            mid = str(m.get("name", "")).removeprefix("models/")
            if not mid:
                continue
            if not want_embed and not _is_chat(mid):
                continue
            out.append({"id": mid, "free": True})
        return out

    params = {"output_modalities": "embeddings"} if (want_embed and kind == "openrouter") else None
    r = await client.get(base_url.rstrip("/") + "/models", headers=auth_headers(api_key), params=params)
    out = []
    for m in r.json().get("data", []):
        mid = str(m.get("id", "")).removeprefix("models/")
        if not mid:
            continue
        if want_embed:
            if kind != "openrouter" and not _is_embedding(mid):
                continue
            free = _pricing_free(m, mid) if kind in ("openrouter", "kilocode") else True
            out.append({"id": mid, "free": free})
            continue
        if want_speech:
            if not _is_speech(mid):
                continue
            free = _pricing_free(m, mid) if kind in ("openrouter", "kilocode") else True
            out.append({"id": mid, "free": free})
            continue
        if not _is_chat(mid):
            continue
        if kind == "openrouter":
            if m.get("expiration_date"):
                continue
            arch = m.get("architecture") or {}
            if "text" not in (arch.get("output_modalities") or ["text"]):
                continue
            if "tools" not in (m.get("supported_parameters") or []):
                continue
            free = _pricing_free(m, mid)
        elif kind == "kilocode":
            free = _pricing_free(m, mid)
        elif kind == "ollama_cloud":
            free = mid in _OLLAMA_CLOUD_FREE
        else:
            free = True
        out.append({"id": mid, "free": free})
    return out
