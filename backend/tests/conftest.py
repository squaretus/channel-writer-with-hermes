"""Изоляция async-движка между тестами.

pytest-asyncio даёт каждому тесту свой event loop, а пул asyncpg привязан к тому loop'у, в котором
соединение открылось. Без dispose соединение из прошлого теста живёт в закрытом loop'е и роняет
следующий тест «Event loop is closed». Освобождаем пул после каждого теста → свежие коннекты."""
import pytest

from app.database import engine


@pytest.fixture(autouse=True)
async def _dispose_engine_between_tests():
    yield
    await engine.dispose()
