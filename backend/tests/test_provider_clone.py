"""«Импорт из категории»: clone_provider копирует креды в другую категорию новой строкой без модели
(и выключенной — включить нельзя, пока модель не выбрана). Границы БД — фейк-сессия."""
import uuid

import pytest

from app.models.llm_provider import LlmProvider
from app.schemas.llm_provider import LlmProviderUpdate
from app.services import llm_providers as svc


class _FakeResult:
    def __init__(self, v):
        self._v = v

    def scalar_one_or_none(self):
        return self._v


class _Session:
    def __init__(self, src, max_pos=None):
        self.src = src
        self.max_pos = max_pos
        self.added = []
        self.committed = False

    async def get(self, _m, _pid):
        return self.src

    async def execute(self, _q):
        return _FakeResult(self.max_pos)

    def add(self, o):
        self.added.append(o)

    async def commit(self):
        self.committed = True

    async def refresh(self, _o):
        return None


def _src(model="gemini-flash"):
    p = LlmProvider(
        label="Gemini", provider_type="gemini", category="chat", base_url="https://x/v1",
        api_key="secret", model=model, max_tokens=2048, extra_params={"a": 1},
        reasoning_effort="low", enabled=True,
    )
    p.id = uuid.uuid4()
    return p


async def test_clone_copies_creds_no_model_disabled_tail_position():
    """Клон: те же креды, model='', enabled=False, суффикс категории, позиция — хвост (max+1)"""
    src = _src()
    s = _Session(src, max_pos=3)
    clone = await svc.clone_provider(s, src.id, "embedding")
    assert clone.provider_type == "gemini" and clone.base_url == "https://x/v1"
    assert clone.api_key == "secret" and clone.max_tokens == 2048
    assert clone.extra_params == {"a": 1} and clone.reasoning_effort == "low"
    assert clone.category == "embedding"
    assert clone.model == "" and clone.enabled is False
    assert clone.position == 4 and clone.label.endswith(" · embedding")
    assert s.committed and clone in s.added


async def test_clone_unknown_source_returns_none():
    assert await svc.clone_provider(_Session(None), uuid.uuid4(), "chat") is None


async def test_enable_without_model_raises():
    """Нельзя включить провайдера без выбранной модели (клон с model='') → ValueError (роут → 422)"""
    p = _src(model="")
    p.enabled = False

    class _S2:
        async def get(self, _m, _pid):
            return p

        async def commit(self):
            return None

        async def refresh(self, _o):
            return None

    with pytest.raises(ValueError):
        await svc.update_provider(_S2(), p.id, LlmProviderUpdate(enabled=True))
