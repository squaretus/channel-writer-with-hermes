"""Честное представительство источников в окне, которое видит агент.

Проблема (прод, 16.07.2026) — НЕ в том, что агент видит лишнее, а в том, что видит перекошенное:
из ~1500 pending 763 давал Hacker News, и в окне из 12 свежих новостей ~60% было им же («British
Steel taken into public ownership», «SpaceX stock slides»). Профильные каналы тонули.

Здесь НЕТ тематического отбора, скоринга и отсева: тему выбирает агент, это его работа. Мы лишь
даём каждому источнику голос в окне и показываем форму ленты, чтобы перекос был виден ему, а не
скрыт от него.
"""
from __future__ import annotations

from collections import Counter, defaultdict


def diversify(messages: list, *, limit: int, max_per_source: int = 3) -> list:
    """Round-robin по источникам с сохранением свежести внутри каждого.

    Порядок: сначала самая свежая новость каждого источника, потом вторая каждого и т.д. Источник
    не занимает больше `max_per_source` мест, пока другим есть что показать. Если материала мало,
    ограничение отпускается — лучше добрать из HN, чем отдать полупустое окно.
    """
    by_source: dict[str, list] = defaultdict(list)
    for m in messages:
        by_source[getattr(m, "channel_key", "") or ""].append(m)

    picked: list = []
    rounds = 0
    while len(picked) < limit and rounds < max_per_source:
        added = False
        for items in by_source.values():
            if len(items) > rounds:
                picked.append(items[rounds])
                added = True
                if len(picked) >= limit:
                    break
        if not added:
            break
        rounds += 1

    if len(picked) < limit:
        taken = {id(m) for m in picked}
        for m in messages:
            if len(picked) >= limit:
                break
            if id(m) not in taken:
                picked.append(m)
    return picked[:limit]


def feed_shape(messages: list, total_pending: int) -> dict:
    """Форма ленты: сколько всего ждёт и как это распределено по источникам. Агент должен видеть
    перекос сам — это контекст для суждения, а не повод что-то за него отфильтровать."""
    counts = Counter((getattr(m, "channel_title", "") or "?") for m in messages)
    return {
        "total_pending": total_pending,
        "by_source": dict(counts.most_common()),
    }
