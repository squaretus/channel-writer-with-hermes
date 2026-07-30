"""Явные MCP capability-профили.

Новый файл инструмента сам по себе не становится доступен ни одному Hermes: модуль должен быть
осознанно добавлен в конкретный allowlist ниже. Это серверная граница, а не подсказка клиенту.
"""

from __future__ import annotations

from typing import Literal


McpProfile = Literal[
    "personal", "personal-mail", "editorial-interactive", "editorial-cron", "admin-read"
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
    # Почта как ПАМЯТЬ — в разговоре она обязана быть, иначе «где я это покупал» не работает.
    # Записи здесь нет: очередь на отписку наполняется только в автономном проходе.
    "mail_search",
    "mail_read",
    "mail_thread",
    "mail_streams",
    "list_editorial_capabilities",
    "get_editorial_status",
    "list_editorial_runs",
    "set_editorial_enabled",
    "editorial_feed",
    "edit_post",
    "delete_post",
    "latest_owner_image",
    "read_soul",
    "edit_soul",
    "generate_editorial_image",
    "publish_researched_post",
    "finish_editorial_run",
)

# Недельный разбор почты. Здесь СОЗНАТЕЛЬНО нет `read_url` и `web_search`: почта — открытый вектор
# prompt injection, и без исходящего канала инъекции некуда девать данные. Единственная запись —
# `mail_queue_add`, и та пишет в нашу таблицу решений, а не в ящик.
_PERSONAL_MAIL = (
    "mail_search",
    "mail_read",
    "mail_thread",
    "mail_streams",
    "mail_queue_add",
    "finish_mail_pass",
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

# Витрина живёт внутри backend, не запускается как MCP endpoint. Ей нужен union для отображения
# исходников и метаданных, но этот union никогда не выдаётся Hermes.
_ALL_TOOL_MODULES = (
    "delete_messages",
    "delete_post",
    "edit_post",
    "edit_soul",
    "editorial_feed",
    "find_posts",
    "finish_editorial_run",
    "finish_mail_pass",
    "generate_editorial_image",
    "get_archive",
    "get_editorial_status",
    "get_pending",
    "get_post_info",
    "get_posted",
    "latest_owner_image",
    "list_editorial_capabilities",
    "list_editorial_runs",
    "mail_queue_add",
    "mail_read",
    "mail_search",
    "mail_streams",
    "mail_thread",
    "publish_researched_post",
    "read_message",
    "read_soul",
    "read_url",
    "recent_posts",
    "set_editorial_enabled",
    "set_status",
    "web_search",
)

_PROFILES: dict[str, tuple[str, ...]] = {
    "personal": _PERSONAL,
    "personal-mail": _PERSONAL_MAIL,
    "editorial-interactive": _EDITORIAL_INTERACTIVE,
    "editorial-cron": _EDITORIAL_CRON,
    "admin-read": _ALL_TOOL_MODULES,
}


def tool_modules(profile: str) -> tuple[str, ...]:
    try:
        return _PROFILES[profile]
    except KeyError as exc:
        raise ValueError(f"unknown MCP profile: {profile}") from exc


def profiles_for_tool(name: str) -> list[str]:
    return [profile for profile, modules in _PROFILES.items() if profile != "admin-read" and name in modules]
