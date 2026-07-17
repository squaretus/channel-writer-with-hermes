"""Явные MCP capability-профили.

Новый файл инструмента сам по себе не становится доступен ни одному Hermes: модуль должен быть
осознанно добавлен в конкретный allowlist ниже. Это серверная граница, а не подсказка клиенту.
"""

from __future__ import annotations

from typing import Literal


McpProfile = Literal[
    "personal", "editorial-interactive", "editorial-cron", "editorial-delegated", "admin-read"
]

_PERSONAL = (
    "get_pending",
    "get_archive",
    "get_posted",
    "recent_posts",
    "find_posts",
    "get_post_info",
    "read_message",
    "web_search",
    "read_url",
    "list_editorial_capabilities",
    "request_editorial_run",
    "get_editorial_run",
    "get_editorial_status",
    "list_editorial_runs",
    "set_editorial_enabled",
    "request_workspace_approval",
    "decide_workspace_approval",
    "get_workspace_approval",
    "editorial_feed",
    "get_draft",
    "get_latest_draft",
    "save_draft",
    "edit_draft",
    "delete_draft",
    "reject_draft",
    "approve_draft",
    "edit_post",
    "delete_post",
    "latest_owner_image",
    "read_soul",
    "edit_soul",
    "generate_editorial_image",
    "publish_researched_post",
    "finish_editorial_run",
)

_EDITORIAL_INTERACTIVE = (
    "editorial_feed",
    "get_pending",
    "get_archive",
    "get_posted",
    "recent_posts",
    "find_posts",
    "get_post_info",
    "read_message",
    "web_search",
    "read_url",
    "get_draft",
    "get_latest_draft",
    "save_draft",
    "edit_draft",
    "delete_draft",
    "reject_draft",
    "approve_draft",
    "edit_post",
    "delete_post",
    "latest_owner_image",
    "read_soul",
    "edit_soul",
)

_EDITORIAL_CRON = (
    "editorial_feed",
    "get_pending",
    "get_archive",
    "recent_posts",
    "read_message",
    "web_search",
    "read_url",
    "generate_editorial_image",
    "publish_researched_post",
    "finish_editorial_run",
)

# Runs API получает отдельный физический endpoint. Он может исследовать и сохранять черновик,
# но в его registry нет ни одного инструмента публичной записи или изменения persona.
_EDITORIAL_DELEGATED = (
    "editorial_feed",
    "get_pending",
    "get_archive",
    "get_posted",
    "recent_posts",
    "find_posts",
    "get_post_info",
    "read_message",
    "web_search",
    "read_url",
    "get_draft",
    "get_latest_draft",
    "save_draft",
    "edit_draft",
)

# Витрина живёт внутри backend, не запускается как MCP endpoint. Ей нужен union для отображения
# исходников и метаданных, но этот union никогда не выдаётся Hermes.
_ALL_TOOL_MODULES = (
    "approve_draft",
    "delete_draft",
    "decide_workspace_approval",
    "delete_messages",
    "delete_post",
    "edit_draft",
    "edit_post",
    "edit_soul",
    "editorial_feed",
    "find_posts",
    "finish_editorial_run",
    "generate_editorial_image",
    "get_archive",
    "get_draft",
    "get_editorial_run",
    "get_editorial_status",
    "get_latest_draft",
    "get_pending",
    "get_post_info",
    "get_posted",
    "get_workspace_approval",
    "latest_owner_image",
    "list_editorial_capabilities",
    "list_editorial_runs",
    "publish",
    "publish_researched_post",
    "read_message",
    "read_soul",
    "read_url",
    "recent_posts",
    "reject_draft",
    "request_editorial_run",
    "request_workspace_approval",
    "save_draft",
    "set_editorial_enabled",
    "set_status",
    "web_search",
)

_PROFILES: dict[str, tuple[str, ...]] = {
    "personal": _PERSONAL,
    "editorial-interactive": _EDITORIAL_INTERACTIVE,
    "editorial-cron": _EDITORIAL_CRON,
    "editorial-delegated": _EDITORIAL_DELEGATED,
    "admin-read": _ALL_TOOL_MODULES,
}


def tool_modules(profile: str) -> tuple[str, ...]:
    try:
        return _PROFILES[profile]
    except KeyError as exc:
        raise ValueError(f"unknown MCP profile: {profile}") from exc


def profiles_for_tool(name: str) -> list[str]:
    return [profile for profile, modules in _PROFILES.items() if profile != "admin-read" and name in modules]
