"""Витрина MCP: реестр содержит РОВНО ожидаемый набор тулов с категориями.
Защита от «потеряли/переименовали тул при рефакторе» — иначе у Hermes поедут схемы."""
from app.mcp import mcp

_EXPECTED = {
    "get_pending": "Сбор/лента",
    "get_posted": "Сбор/лента",
    "read_message": "Сбор/лента",
    "set_status": "Сбор/лента",
    "delete_messages": "Сбор/лента",
    "read_url": "Сбор/лента",
    "web_search": "Сбор/лента",
    "get_archive": "Сбор/лента",
    "recent_posts": "Сбор/лента",
    "find_posts": "Сбор/лента",
    "publish": "Публикация",
    "delete_post": "Публикация",
    "edit_post": "Публикация",
    "get_post_info": "Публикация",
    "latest_owner_image": "Публикация",
    "save_draft": "Черновики/одобрение",
    "get_latest_draft": "Черновики/одобрение",
    "get_draft": "Черновики/одобрение",
    "edit_draft": "Черновики/одобрение",
    "approve_draft": "Черновики/одобрение",
    "reject_draft": "Черновики/одобрение",
    "delete_draft": "Черновики/одобрение",
    "read_soul": "Персона",
    "edit_soul": "Персона",
}


def _tools():
    return mcp._tool_manager.list_tools()


def test_registry_has_exactly_expected_tools():
    """Ровно 24 тула, набор имён совпадает — ничего не потеряли и не добавили лишнего."""
    names = {t.name for t in _tools()}
    assert names == set(_EXPECTED)


def test_every_tool_has_correct_category():
    """У каждого тула проставлена ожидаемая категория (реестр TOOL_CATEGORIES из файла тула)."""
    from app.mcp.registry import TOOL_CATEGORIES

    for t in _tools():
        cat = TOOL_CATEGORIES.get(t.name)
        assert cat == _EXPECTED[t.name], f"{t.name}: категория {cat!r}"


def test_tools_have_description_and_schema():
    """У каждого тула есть непустое описание (docstring) и JSON-schema параметров."""
    for t in _tools():
        assert t.description and t.description.strip(), t.name
        assert isinstance(t.parameters, dict), t.name
