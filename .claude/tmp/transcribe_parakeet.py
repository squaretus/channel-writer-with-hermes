#!/usr/bin/env python3
"""Транскрибация аудио через NVIDIA Parakeet-TDT-0.6B-V3 (NeMo).

Тестовый скрипт: берёт аудиофайл (любой формат, что читает librosa/soundfile),
приводит к 16 kHz mono WAV, прогоняет через parakeet-tdt-0.6b-v3 и пишет .txt рядом.

Запуск:
    python transcribe_parakeet.py "2026-07-19 21.51.00.ogg"
    python transcribe_parakeet.py            # возьмёт файл по умолчанию (см. ниже)

Модель CPU-friendly, но на CPU медленнее; первый запуск ещё и качает веса (~2.4 GB).
"""

import sys
from pathlib import Path

import librosa
import soundfile as sf

DEFAULT_AUDIO = "2026-07-19 21.51.00.ogg"
TARGET_SR = 16_000


def to_wav_16k_mono(src: Path) -> Path:
    """Читает любой поддерживаемый формат и сохраняет 16 kHz mono WAV рядом."""
    wav_path = src.with_suffix(".16k.wav")
    print(f"[1/3] Конвертация {src.name} -> {wav_path.name} (16 kHz mono)...")
    audio, _ = librosa.load(str(src), sr=TARGET_SR, mono=True)
    sf.write(str(wav_path), audio, TARGET_SR, subtype="PCM_16")
    dur = len(audio) / TARGET_SR
    print(f"      готово, длительность {dur:.1f} c")
    return wav_path


def transcribe(wav_path: Path) -> str:
    import nemo.collections.asr as nemo_asr

    print("[2/3] Загрузка модели nvidia/parakeet-tdt-0.6b-v3 (первый раз — качает веса)...")
    model = nemo_asr.models.ASRModel.from_pretrained(
        model_name="nvidia/parakeet-tdt-0.6b-v3"
    )
    print("[3/3] Транскрибация...")
    output = model.transcribe([str(wav_path)])
    # NeMo возвращает список объектов с .text (или просто строки в старых версиях)
    result = output[0]
    return getattr(result, "text", result)


def main() -> None:
    audio_arg = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_AUDIO
    src = Path(audio_arg).expanduser()
    if not src.exists():
        sys.exit(f"Файл не найден: {src}")

    wav_path = to_wav_16k_mono(src)
    text = transcribe(wav_path)

    out_txt = src.with_suffix(".txt")
    out_txt.write_text(text + "\n", encoding="utf-8")

    print("\n===== ТЕКСТ =====")
    print(text)
    print("=================")
    print(f"\nСохранено в: {out_txt}")


if __name__ == "__main__":
    main()
