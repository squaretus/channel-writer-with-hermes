"""Routing-contract инъекция прокси при включённом Tool Search.

Причина (11.07.2026): при TOOL_SEARCH_MODE=on Hermes даёт модели мост tool_call для отложенных
тулов; слабая модель заворачивает и ПРЯМОЙ тул в tool_call → «not a deferrable tool» → зацикливание.
Прокси добавляет короткий контракт в system, только когда мост tool_call реально в запросе. Pure —
без сети.
"""
from app.llm_proxy import _inject_routing_contract


def _tools(*names):
    return [{"type": "function", "function": {"name": n}} for n in names]


def test_injects_contract_when_tool_call_bridge_present():
    """Есть мост tool_call → контракт дописан в system[0], прямые тулы перечислены, вернулось True"""
    body = {
        "messages": [
            {"role": "system", "content": "SOUL персона."},
            {"role": "user", "content": "постим?"},
        ],
        "tools": _tools("tool_search", "tool_describe", "tool_call", "mcp__tgchan__web_search"),
    }
    assert _inject_routing_contract(body) is True
    sys = body["messages"][0]["content"]
    assert sys.startswith("SOUL персона.")  # исходный system не потёрт
    assert "Контракт вызова тулов" in sys
    assert "mcp__tgchan__web_search" in sys  # прямой тул назван точным именем
    assert "tool_search" not in sys.split("Прямые тулы этого запроса:")[1].split(".")[0]  # мосты не в списке прямых
    assert len(body["messages"]) == 2  # новый system не добавлен, дописан в существующий


def test_noop_without_tool_call_bridge():
    """Tool Search off (нет tool_call) → инъекция ничего не делает, вернулось False"""
    body = {
        "messages": [{"role": "system", "content": "SOUL"}, {"role": "user", "content": "?"}],
        "tools": _tools("mcp__tgchan__web_search", "mcp__tgchan__get_pending"),
    }
    before = [dict(m) for m in body["messages"]]
    assert _inject_routing_contract(body) is False
    assert body["messages"] == before


def test_inserts_system_when_none_present():
    """Нет ведущего system → контракт вставлен новым system-сообщением в начало"""
    body = {
        "messages": [{"role": "user", "content": "?"}],
        "tools": _tools("tool_call", "tool_search"),
    }
    assert _inject_routing_contract(body) is True
    assert body["messages"][0]["role"] == "system"
    assert "Контракт вызова тулов" in body["messages"][0]["content"]
    assert len(body["messages"]) == 2
