"""PURE: разбиение длинного текста на чанки для эмбеддинга. Без сети/зависимостей — unit-тест.

Рекурсивный сплит по всё более мелким разделителям (абзац → строка → предложение → слово), склейка
кусочков в окна ~target символов с overlap. Принцип как у RecursiveCharacterTextSplitter (rag_bot),
но без langchain-зависимости."""
from __future__ import annotations

_SEPARATORS = ["\n\n", "\n", ". ", " ", ""]
_MIN_CHUNK = 40  # не эмбедим огрызки короче — шум


def _split_by(text: str, sep: str) -> list[str]:
    if sep == "":
        return list(text)
    parts = text.split(sep)
    # вернуть разделитель к кускам (кроме последнего), чтобы склейка не теряла границы
    return [p + sep for p in parts[:-1]] + parts[-1:] if len(parts) > 1 else parts


def _recursive(text: str, target: int, seps: list[str]) -> list[str]:
    if len(text) <= target or not seps:
        return [text]
    sep, *rest = seps
    pieces = _split_by(text, sep)
    if len(pieces) == 1:  # разделитель не встретился — на следующий уровень
        return _recursive(text, target, rest)
    out: list[str] = []
    for p in pieces:
        out.extend(_recursive(p, target, rest) if len(p) > target else [p])
    return out


def chunk_text(text: str, *, target: int = 1200, overlap: int = 150) -> list[str]:
    """Разбить текст на чанки ~target символов с перекрытием overlap. Возвращает [] для пустого.

    Короткий текст (≤ target) → один чанк. Слишком мелкие хвосты (< _MIN_CHUNK) склеиваются с
    предыдущим окном."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= target:
        return [text]

    pieces = _recursive(text, target, _SEPARATORS)
    chunks: list[str] = []
    buf = ""
    for p in pieces:
        if len(buf) + len(p) <= target:
            buf += p
            continue
        if buf.strip():
            chunks.append(buf.strip())
        # старт нового окна с overlap-хвостом предыдущего (семантическая непрерывность)
        tail = buf[-overlap:] if overlap and buf else ""
        buf = tail + p
    if buf.strip():
        chunks.append(buf.strip())

    # слить слишком короткие хвосты с предыдущим чанком
    merged: list[str] = []
    for c in chunks:
        if merged and len(c) < _MIN_CHUNK:
            merged[-1] = f"{merged[-1]} {c}".strip()
        else:
            merged.append(c)
    return merged
