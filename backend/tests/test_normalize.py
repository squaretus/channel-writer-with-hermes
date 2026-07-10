"""Тесты pure-хелперов нормализации и дедупа (без Telethon, без I/O)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.telegram.normalize import (
    build_item,
    content_hash,
    derive_title,
    is_within_window,
    message_url,
    normalize_text,
)


def test_normalize_text_collapses_whitespace_and_lowercases():
    """Нормализация схлопывает пробелы, обрезает края и приводит к нижнему регистру"""
    assert normalize_text("  Привет\n\t Мир  ") == "привет мир"
    assert normalize_text(None) == ""


def test_content_hash_stable_for_same_input():
    """Один и тот же контент даёт один хеш — основа дедупа между прогонами"""
    a = content_hash("Заголовок", "текст", "https://t.me/x/1")
    b = content_hash("заголовок ", " ТЕКСТ", "https://t.me/x/1")
    assert a == b, "хеш не должен зависеть от регистра и лишних пробелов"


def test_content_hash_differs_for_different_input():
    """Разный контент даёт разный хеш"""
    assert content_hash("a", "b") != content_hash("a", "c")


def test_message_url_for_public_channel_uses_username():
    """У публичного канала ссылка строится по username"""
    assert message_url("durov", 777, 42) == "https://t.me/durov/42"


@pytest.mark.parametrize(
    "channel_id, expected",
    [
        (-1001234567890, "https://t.me/c/1234567890/9"),
        (1234567890, "https://t.me/c/1234567890/9"),
        ("-1001234567890", "https://t.me/c/1234567890/9"),
    ],
)
def test_message_url_for_private_channel_strips_marker(channel_id, expected):
    """Без username ссылка идёт через /c/ с internal id без префикса -100"""
    assert message_url(None, channel_id, 9) == expected


def test_derive_title_takes_first_nonempty_line():
    """Заголовок берётся из первой непустой строки текста"""
    assert derive_title("\n  Первая строка\nвторая", "fallback") == "Первая строка"


def test_derive_title_falls_back_for_empty_text():
    """Для пустого текста (медиа без подписи) используется fallback-название канала"""
    assert derive_title("", "Мой канал") == "Мой канал"
    assert derive_title(None, "Мой канал") == "Мой канал"


def test_build_item_produces_common_schema():
    """build_item собирает общую схему элемента со всеми обязательными полями"""
    item = build_item(
        message_id=10,
        text="Заголовок новости\nподробности",
        channel_title="Хабр",
        username="habr",
        channel_id=555,
        published_at="2026-06-24T10:00:00+00:00",
    )
    assert item["id"] == "tg:555:10"
    assert item["source"] == "tg:habr"
    assert item["title"] == "Заголовок новости"
    assert item["url"] == "https://t.me/habr/10"
    assert item["hash"] == content_hash("Заголовок новости", item["text"], item["url"])


def test_is_within_window_boundary():
    """Сообщение новее или равно cutoff — внутри окна; старше — вне окна"""
    now = datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc)
    cutoff = now - timedelta(hours=3)
    assert is_within_window(now, cutoff) is True
    assert is_within_window(cutoff, cutoff) is True
    assert is_within_window(cutoff - timedelta(seconds=1), cutoff) is False


def test_is_ad_detects_promo():
    """Реклама MWS (замаскированная под «реалити-проект») и явные CTA → is_ad=True"""
    from app.telegram.normalize import is_ad
    mws = ("Знаете ли вы, как устроены балансировщики?",
           "Приглашаем в реалити-проект «Создавая облако». Регистрируйтесь в облаке MWS Cloud Platform "
           "и попробуйте превью-версию нового балансировщика, мы как раз только что её запустили. "
           "Попробовать балансировщик в MWS Cloud Platform")
    assert is_ad(*mws) is True
    assert is_ad("Скидка!", "по промокоду HABR скидка 30%, успей зарегистрироваться") is True
    assert is_ad("Спонсор", "На правах рекламы. erid: 2Vfnxy") is True


def test_is_ad_keeps_real_news():
    """Настоящие новости не считаются рекламой"""
    from app.telegram.normalize import is_ad
    assert is_ad("GPT-6 вышла", "Anthropic выпустила Claude 5, попробуйте в консоли — говорят, лучше.") is False
    assert is_ad("Исследование", "Учёные из MIT показали новый метод обучения нейросетей на 40% быстрее.") is False


@pytest.mark.parametrize("url", [
    "https://t.me/vibecoding_tg/3425",
    "http://t.me/s/somechannel/12",
    "https://telegram.me/durov/1",
    "https://telesco.pe/channel/99",
    "t.me/channel/1",
])
def test_is_telegram_url_detects_telegram_links(url):
    """Ссылки на телеграм-посты распознаются — их нельзя читать read_url и ставить в «Источник»"""
    from app.telegram.normalize import is_telegram_url
    assert is_telegram_url(url) is True


@pytest.mark.parametrize("url", [
    "https://arxiv.org/abs/2401.12345",
    "https://astro.build/blog/astro-7/",
    "https://blog.google/technology/ai/",
    "https://not-t.me.evil.com/x",  # host заканчивается на .com, а не .t.me
    "",
    None,
])
def test_is_telegram_url_passes_external_articles(url):
    """Внешние первоисточники (arxiv/блоги/СМИ) не считаются телеграм-ссылками"""
    from app.telegram.normalize import is_telegram_url
    assert is_telegram_url(url) is False


def test_strip_publish_meta_removes_approval_cta():
    """Служебный хвост «Ответь да для публикации…» срезается — он не должен уйти в канал"""
    from app.telegram.normalize import strip_publish_meta
    post = (
        "🎯 Заголовок\n\nТело поста тут.\n\n"
        "Источник: https://geekwire.com/2026/x\n\n"
        'Ответь «да» для публикации, или напиши правки.'
    )
    out = strip_publish_meta(post)
    assert out.endswith("Источник: https://geekwire.com/2026/x")
    assert "да" not in out.split("\n")[-1].lower()
    assert "напиши правки" not in out


def test_strip_publish_meta_handles_variants():
    """Разные формулировки CTA (кавычки, «напишите правки») тоже срезаются"""
    from app.telegram.normalize import strip_publish_meta
    assert strip_publish_meta('Пост.\nОтветь "да" для публикации или напишите правки').strip() == "Пост."
    assert strip_publish_meta("Пост.\n\nНапиши правки, либо да для публикации.").strip() == "Пост."
    assert strip_publish_meta("Пост.\n\nжду апрува публикации или правки").strip() == "Пост."


def test_strip_publish_meta_keeps_normal_post():
    """Обычный пост без служебного хвоста не меняется (включая строку Источник)"""
    from app.telegram.normalize import strip_publish_meta
    post = "🎯 Заголовок\n\nТело.\n\nИсточник: https://x.io/a"
    assert strip_publish_meta(post) == post
    assert strip_publish_meta("Просто текст без источника") == "Просто текст без источника"


def test_strip_for_channel_removes_source_and_cta():
    """Для канала убираем и служебный хвост, и строку «Источник» (владельцу источник показываем отдельно)"""
    from app.telegram.normalize import strip_for_channel
    post = (
        "🎯 Заголовок\n\nТело поста.\n\n"
        "Источник: https://geekwire.com/2026/x\n\n"
        'Ответь «да» для публикации, или напиши правки.'
    )
    out = strip_for_channel(post)
    assert out == "🎯 Заголовок\n\nТело поста."
    assert "Источник" not in out and "да" not in out.lower()


def test_strip_for_channel_no_source_unchanged():
    """Пост без источника в канал уходит как есть"""
    from app.telegram.normalize import strip_for_channel
    assert strip_for_channel("🎯 Тема\n\nТекст.") == "🎯 Тема\n\nТекст."


@pytest.mark.parametrize("ref,expected", [
    ("https://t.me/mychannel/128", 128),
    ("https://t.me/c/1234567890/57", 57),
    ("t.me/mychannel/9", 9),
    ("128", 128),
    (128, 128),
    ("https://t.me/mychannel", None),
    ("мусор", None),
    (None, None),
])
def test_parse_channel_message_id(ref, expected):
    """message_id вытаскивается из ссылки на пост (последний числовой сегмент) или из числа"""
    from app.telegram.normalize import parse_channel_message_id
    assert parse_channel_message_id(ref) == expected
