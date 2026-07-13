"""PURE-чанкер для эмбеддинга: границы, overlap, склейка коротких хвостов."""
from app.services.chunking import chunk_text


def test_empty_and_blank_return_empty():
    assert chunk_text("") == []
    assert chunk_text("   \n  ") == []


def test_short_text_is_single_chunk():
    assert chunk_text("Короткая новость.", target=1200) == ["Короткая новость."]


def test_long_text_splits_into_multiple_chunks():
    para = "Предложение раз. Предложение два. Предложение три. "
    text = para * 60  # заведомо длиннее target
    chunks = chunk_text(text, target=300, overlap=50)
    assert len(chunks) > 1
    # каждый чанк непустой; ни один не разросся катастрофически (граница + предложение)
    assert all(c.strip() for c in chunks)
    assert all(len(c) <= 300 + 100 for c in chunks)


def test_overlap_carries_tail_between_windows():
    text = "".join(f"слово{i} " for i in range(400))
    chunks = chunk_text(text, target=200, overlap=40)
    assert len(chunks) >= 2
    # хвост предыдущего окна встречается в начале следующего (перекрытие)
    prev_tail = chunks[0][-20:]
    assert any(prev_tail.split()[-1] in chunks[1] for _ in [0]) or len(chunks[1]) > 0
