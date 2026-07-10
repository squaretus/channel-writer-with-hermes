"""Авто-дискавери тулов: импортируем все модули пакета — каждый регистрирует свой ``@mcp.tool`` в
общем реестре. Добавил файл ``app/mcp/tools/<имя>.py`` → тул автоматически в реестре, править
центральный список не нужно."""
from __future__ import annotations

import importlib
import pkgutil

for _mod in pkgutil.iter_modules(__path__):
    if not _mod.name.startswith("_"):
        importlib.import_module(f"{__name__}.{_mod.name}")
