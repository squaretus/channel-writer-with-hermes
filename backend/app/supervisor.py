from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable


class Supervisor:
    """Держит фоновую таску живой: при неожиданном завершении (кроме отмены) логирует и перезапускает.

    Нужен для lifespan-задач (rss-poller, archiver): create_task без надзора глотает падение
    корутины ДО её внутреннего while-цикла — задача молча умирает.
    """

    def __init__(self, factory: Callable[[], Awaitable[None]], name: str) -> None:
        self._factory = factory
        self._name = name
        self._stopping = False
        self.restarts = 0
        self.task: asyncio.Task | None = None
        self._start()

    def _start(self) -> None:
        self.task = asyncio.create_task(self._factory())
        self.task.add_done_callback(self._on_done)

    def _on_done(self, task: asyncio.Task) -> None:
        if self._stopping or task.cancelled():
            return
        exc = task.exception()
        print(f"[supervisor] {self._name} завершился ({exc!r}) — перезапуск")
        self.restarts += 1
        self._start()

    async def stop(self) -> None:
        self._stopping = True
        if self.task is not None:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
