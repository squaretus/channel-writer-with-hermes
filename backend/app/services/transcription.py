"""Распознавание речи (ASR) через speech-провайдера реестра поверх OpenAI-совместимого
POST /audio/transcriptions. Образец — services/embeddings.py, но тело — MULTIPART (файл), а не JSON:
поэтому НЕ используем provider_headers (он навешивает Content-Type: application/json) — только
auth_headers, а multipart-boundary httpx проставляет сам по files=.

Клиент httpx передаётся параметром (инъекция для тестов, как embed_texts/run_provider_test)."""
from __future__ import annotations

import httpx

from ..models.llm_provider import LlmProvider
from .provider_types import auth_headers, provider_endpoint

# model/file прокидывать через extra_params нельзя: model ставит сам провайдер, file — это аудио.
_AUDIO_PROTECTED = frozenset({"model", "file"})


def build_transcription_data(provider: LlmProvider) -> dict:
    """Form-поля запроса /audio/transcriptions (кроме самого файла): {model} + доп-параметры
    провайдера (extra_params, только openai_compat; напр. language='ru', temperature,
    response_format, prompt). model/file переопределить нельзя."""
    data: dict = {"model": provider.model}
    for k, v in (getattr(provider, "extra_params", None) or {}).items():
        if k not in _AUDIO_PROTECTED:
            data[k] = v
    return data


async def transcribe_audio(
    client: httpx.AsyncClient,
    provider: LlmProvider,
    audio: bytes,
    filename: str,
    content_type: str,
) -> str:
    """Распознать аудио одним запросом → текст. Multipart: files={file}, data={model, ...}.
    Бросает на не-200/сетевой сбой (вызывающий решает, что делать — как embed_texts)."""
    url = provider_endpoint(provider, "/audio/transcriptions")
    files = {"file": (filename, audio, content_type)}
    data = build_transcription_data(provider)
    headers = auth_headers(provider.api_key)  # без json Content-Type — multipart ставит httpx
    r = await client.post(url, files=files, data=data, headers=headers, timeout=120)
    r.raise_for_status()
    return (r.json() or {}).get("text", "")
