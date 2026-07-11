"""Листинг ЧАТ-моделей провайдера per-type — без ORM-объекта, чтобы переиспользовать и в форме
добавления (POST /admin/llm-provider-types/{type}/models — ДО сохранения провайдера).

Только модели, годные для chat/completions с tools; не-чатовые (эмбеддинги/tts/whisper/
deep-research/картинки/модерация) отсеиваются — иначе выбор такой модели даёт 400.
"""
from __future__ import annotations

import httpx

from .provider_types import auth_headers

# Паттерны НЕ-чатовых/спец-моделей — отсеиваем по id. Для Gemini это ЕДИНСТВЕННЫЙ способ убрать
# спец-семейства (robotics, deep-research и т.п.): в API нет поля deprecated/availability, поэтому
# депрекнутые модели числятся с generateContent, но 404 на вызове (подтверждено докой Google).
# guard/safeguard/moderation — модерация; compound — Groq без кастомных tools; embed/imagen/tts/… — не чат.
_NONCHAT = ("embed", "whisper", "tts", "guard", "safeguard", "moderation", "deep-research",
            "imagen", "rerank", "veo", "lyria", "native-audio", "-image", "-ocr", "compound",
            "robotics", "gemma-3n", "learnlm")


def _is_chat(mid: str) -> bool:
    m = mid.lower()
    return not any(x in m for x in _NONCHAT)


# Эмбеддинг-модели: у всех типов, КРОМЕ Gemini, отличаются только по подстроке id (структурного
# признака нет — зеркало blocklist _NONCHAT). Ведётся вручную, как _OLLAMA_CLOUD_FREE.
_EMBEDDING = ("embed", "text-embedding", "bge", "arctic-embed", "gte-", "e5-",
              "voyage", "jina-embed", "rerank")


def _is_embedding(mid: str) -> bool:
    m = mid.lower()
    return any(x in m for x in _EMBEDDING)


# Speech-to-text модели: структурного признака в /models нет (Groq отдаёт whisper вперемешку с чатом) →
# подстрочный allowlist, как _EMBEDDING. Ведётся вручную.
_SPEECH = ("whisper", "distil-whisper", "transcribe")


def _is_speech(mid: str) -> bool:
    m = mid.lower()
    return any(x in m for x in _SPEECH)


def _pricing_free(m: dict, mid: str) -> bool:
    """free по OpenRouter-стилю: :free-суффикс ИЛИ нулевая цена prompt+completion."""
    pr = m.get("pricing") or {}
    return mid.endswith(":free") \
        or (str(pr.get("prompt", "0")) in ("0", "0.0") and str(pr.get("completion", "0")) in ("0", "0.0"))


# Ollama Cloud НЕ отдаёт признак free/paid ни в /v1/models, ни в /api/tags (проверено 11.07.2026) —
# список бесплатных ведём ВРУЧНУЮ, правим по мере наблюдений. Источник — владелец.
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
            return []  # gemini не speech-провайдер (форма его туда не пустит; защита от stale-строк)
        # У OpenAI-compat /models нет возможностей → берём НАТИВНЫЙ endpoint с supportedGenerationMethods.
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
            if not want_embed and not _is_chat(mid):  # для эмбеддингов capability авторитетна
                continue
            out.append({"id": mid, "free": True})  # ключ free-tier; цену Gemini не отдаёт
        return out

    # OpenRouter НЕ отдаёт эмбеддинги в дефолтном /models — нужен фильтр по output-модальности
    # (подтверждено докой + API: `?output_modalities=embeddings`). Эндпоинт авторитетен →
    # подстрочный _is_embedding для openrouter не нужен (ловит и `sentence-transformers/...`).
    params = {"output_modalities": "embeddings"} if (want_embed and kind == "openrouter") else None
    r = await client.get(base_url.rstrip("/") + "/models", headers=auth_headers(api_key), params=params)
    out = []
    for m in r.json().get("data", []):
        mid = str(m.get("id", "")).removeprefix("models/")
        if not mid:
            continue
        if want_embed:
            # openrouter уже отфильтрован эндпоинтом по модальности; у остальных признак — подстрока id.
            if kind != "openrouter" and not _is_embedding(mid):
                continue
            free = _pricing_free(m, mid) if kind in ("openrouter", "kilocode") else True
            out.append({"id": mid, "free": free})
            continue
        if want_speech:
            # speech-to-text: признак — подстрока id (whisper/transcribe); openrouter-only фильтры не нужны.
            if not _is_speech(mid):
                continue
            free = _pricing_free(m, mid) if kind in ("openrouter", "kilocode") else True
            out.append({"id": mid, "free": free})
            continue
        if not _is_chat(mid):
            continue
        if kind == "openrouter":
            # По докам OpenRouter: пригодная чат-модель = текстовый вывод + supported_parameters содержит
            # "tools" (function-calling, нужно агенту) + не истёкшая (expiration_date == null).
            if m.get("expiration_date"):
                continue
            arch = m.get("architecture") or {}
            if "text" not in (arch.get("output_modalities") or ["text"]):
                continue
            if "tools" not in (m.get("supported_parameters") or []):
                continue
            free = _pricing_free(m, mid)
        elif kind == "kilocode":
            # KiloCode-гейтвей отдаёт OpenRouter-стиль (pricing + :free-суффикс), но БЕЗ
            # supported_parameters — по tools отфильтровать нельзя, берём все чат-модели.
            free = _pricing_free(m, mid)
        elif kind == "ollama_cloud":
            free = mid in _OLLAMA_CLOUD_FREE  # API признака не даёт → ручной список выше
        else:
            free = True  # groq/opencode/ollama/openai_compat: цен в /models нет — не помечаем платным
        out.append({"id": mid, "free": free})
    return out
