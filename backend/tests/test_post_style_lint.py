from app.services.post_style_lint import lint_post_text, validate_post_language


def test_lint_detects_cjk_inside_russian_word():
    warnings = lint_post_text("становится лучшей推荐кой для кодинга")

    assert warnings == [
        {
            "code": "cjk_characters",
            "message": "В тексте есть CJK-символы: 推荐",
        }
    ]


def test_lint_allows_english_product_names_and_urls():
    text = "OpenAI, ChatGPT, Claude и GPT-5.6 описаны здесь: https://example.com/path?q=ai"

    assert lint_post_text(text) == []


def test_lint_does_not_flag_editorial_phrases():
    text = "Почему это важно: это не баг, а фича. История иллюстрирует фундаментальное противоречие."

    assert lint_post_text(text) == []


def test_language_validation_rejects_fully_english_post():
    text = (
        "Jamie Dimon warns: AI makes cyber threats far worse\n\n"
        "The warning underscores the need for businesses to strengthen cyber defenses now."
    )

    assert validate_post_language(text) == [
        {
            "code": "non_russian_text",
            "message": "Черновик должен быть написан по-русски",
        }
    ]


def test_language_validation_allows_english_names_inside_russian_post():
    text = (
        "OpenAI представила GPT-5.6\n\n"
        "Компания обновила модель и отдельно описала изменения для разработчиков."
    )

    assert validate_post_language(text) == []


def test_autopost_rejects_visible_editorial_scaffold():
    from app.services.post_style_lint import validate_autopost

    result = validate_autopost("**Заголовок**\n\nВнутренний редакторский каркас:\n- событие")
    assert "visible_scaffold" in {e["code"] for e in result.errors}


def test_autopost_requires_two_domains_and_enough_substance():
    from app.services.post_style_lint import validate_autopost

    result = validate_autopost(
        "**Коротко**\n\nОдна сухая фраза.",
        sources=[{"url": "https://one.example/a", "title": "One", "kind": "primary"}],
    )
    assert {"too_short", "insufficient_source_domains"} <= {e["code"] for e in result.errors}
