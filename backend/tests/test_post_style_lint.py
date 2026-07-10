from app.services.post_style_lint import lint_post_text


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
