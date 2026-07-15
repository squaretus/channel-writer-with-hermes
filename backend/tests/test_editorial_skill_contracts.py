"""Статические контракты редакционного поведения Hermes: маршрутизация из SOUL и
инварианты скиллов. Проверяем содержимое файлов skills/SOUL, а не формулировки модели —
чтобы будущие правки промптов не сломали жёсткие продуктовые правила незаметно."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_manual_discovery_routes_to_scout_without_draft():
    """Ручной discovery («что нового») маршрутизируется в news-scout и не создаёт черновик."""
    soul = (ROOT / "hermes/SOUL.md").read_text()
    scout = (ROOT / "hermes/skills/news-scout/SKILL.md").read_text()
    assert "что нового" in soul.lower()
    assert "news-scout" in soul
    assert "4–5" in scout or "4-5" in scout
    assert "не вызывай `save_draft`" in scout.lower()


def test_autopublisher_requires_research_and_hides_internal_scaffold():
    """Автономный cron требует два разных домена и не выводит внутренний каркас наружу."""
    skill = (ROOT / "hermes/skills/news-autopublisher/SKILL.md").read_text()
    assert "два" in skill.lower() and "разных домен" in skill.lower()
    assert "publish_researched_post" in skill
    assert "внутренний редакторский каркас" in skill.lower()
    assert "не вывод" in skill.lower()


def _word_count(rel: str) -> int:
    return len((ROOT / rel).read_text().split())


def test_skill_and_prompt_word_budgets():
    assert _word_count("hermes/skills/news-scout/SKILL.md") <= 300
    assert _word_count("hermes/skills/news-post-writer/SKILL.md") <= 650
    assert _word_count("hermes/skills/news-autopublisher/SKILL.md") <= 750
    assert _word_count("hermes/skills/retro-post-writer/SKILL.md") <= 650
    assert _word_count("hermes/pipeline-prompt.txt") <= 120
