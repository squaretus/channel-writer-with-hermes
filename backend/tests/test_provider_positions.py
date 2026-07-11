"""Порядком цепочки провайдеров владеет СЕРВЕР: create ставит в конец (max+1), reorder — только
атомарный move_provider (свап + пересеквенс 0..n-1 одним commit). Раньше position считал фронт
двумя PATCH — неатомарно, возможны дубли."""
import uuid

import pytest

from app.models.llm_provider import LlmProvider
from app.schemas.llm_provider import LlmProviderCreate, LlmProviderUpdate
from app.services import llm_providers as svc


def _p(label, position):
    p = LlmProvider(
        label=label, position=position, api_key="k", enabled=True,
        model="m", base_url="http://u/v1", max_tokens=None,
    )
    p.id = uuid.uuid4()
    return p


class _FakeResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _Session:
    def __init__(self, max_pos=None):
        self.max_pos = max_pos
        self.added = []
        self.committed = False

    async def execute(self, _q):
        return _FakeResult(self.max_pos)

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.committed = True

    async def refresh(self, obj):
        return None


def test_schemas_do_not_accept_position():
    """position выпилен из Create/Update: клиентское значение молча игнорируется"""
    assert "position" not in LlmProviderCreate.model_fields
    assert "position" not in LlmProviderUpdate.model_fields
    upd = LlmProviderUpdate(position=5)  # лишнее поле не попадает в PATCH-данные
    assert upd.model_dump(exclude_unset=True) == {}


async def test_create_assigns_position_at_tail():
    """Новый провайдер — в конец цепочки: max(position)+1; для пустой таблицы — 0"""
    body = LlmProviderCreate(label="x", provider_type="openai_compat", base_url="http://u/v1", model="m")
    s = _Session(max_pos=4)
    p = await svc.create_provider(s, body)
    assert p.position == 5 and s.committed

    s2 = _Session(max_pos=None)
    assert (await svc.create_provider(s2, body)).position == 0


async def test_move_down_swaps_and_resequences(monkeypatch):
    """Своп с соседом + пересеквенс 0..n-1 (лечит исторические дубли позиций) одним commit"""
    a, b, c = _p("a", 0), _p("b", 0), _p("c", 2)  # дубль позиций из старых двух-PATCH времён

    async def fake_list(_s):
        return [a, b, c]

    monkeypatch.setattr(svc, "list_providers", fake_list)
    s = _Session()
    result = await svc.move_provider(s, a.id, "down")
    assert [p.label for p in result] == ["b", "a", "c"]
    assert [p.position for p in result] == [0, 1, 2]
    assert s.committed


async def test_move_up_on_first_is_noop_but_heals_positions(monkeypatch):
    a, b = _p("a", 3), _p("b", 7)

    async def fake_list(_s):
        return [a, b]

    monkeypatch.setattr(svc, "list_providers", fake_list)
    result = await svc.move_provider(_Session(), a.id, "up")
    assert [p.label for p in result] == ["a", "b"]
    assert [p.position for p in result] == [0, 1]


async def test_move_unknown_id_returns_none(monkeypatch):
    async def fake_list(_s):
        return [_p("a", 0)]

    monkeypatch.setattr(svc, "list_providers", fake_list)
    assert await svc.move_provider(_Session(), uuid.uuid4(), "up") is None


def test_create_defaults_category_chat_and_update_has_no_category():
    """category в Create дефолт «chat»; в Update поля нет (immutable)"""
    body = LlmProviderCreate(label="x", provider_type="openai_compat", base_url="http://u/v1", model="m")
    assert body.category == "chat"
    assert "category" not in LlmProviderUpdate.model_fields


async def test_move_stays_within_category(monkeypatch):
    """Reorder идёт внутри категории: чат-строка свапается с чат-соседом, эмбеддинг не трогается"""
    c0, c1, e0 = _p("c0", 0), _p("c1", 1), _p("e0", 0)
    c0.category = c1.category = "chat"
    e0.category = "embedding"

    async def fake_list(_s):
        return [c0, e0, c1]

    monkeypatch.setattr(svc, "list_providers", fake_list)
    result = await svc.move_provider(_Session(), c0.id, "down")
    labels = [p.label for p in result]
    assert labels.index("c1") < labels.index("c0")  # c1 стал перед c0 внутри чата
    assert e0.position == 0  # эмбеддинг не пересеквенирован
