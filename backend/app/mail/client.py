"""ГРАНИЦА (сеть): IMAP только на чтение.

Папка открывается через ``folder.set(..., readonly=True)`` (IMAP EXAMINE), письма тянутся с
``mark_seen=False`` (BODY.PEEK). Поэтому чтение НЕ ставит флаг ``\\Seen`` — это свойство протокола,
а не аккуратность вызывающего, и именно так выполняется запрет «не менять статус прочтения».

Роли папок определяются по RFC 6154 (SPECIAL-USE); там, где сервер их не отдаёт, — по известным
именам конкретных провайдеров.

Пароль сюда передаётся уже расшифрованным, явным аргументом. Расшифровка — забота вызывающего
(`services/mail_secrets.py`), и это делает видимым, у кого есть ключ: у `backend` и `worker` есть,
у агентского `mcp-personal-mail` — нет.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

from imap_tools import MailBox, MailMessage

_SPECIAL_USE = {
    "\\Inbox": "inbox",
    "\\Sent": "sent",
    "\\Drafts": "drafts",
    "\\Junk": "spam",
    "\\Trash": "trash",
    "\\Archive": "archive",
    "\\All": "archive",
}

_BY_NAME = {
    "inbox": "inbox",
    "[gmail]/spam": "spam",
    "[gmail]/trash": "trash",
    "[gmail]/all mail": "archive",
    "[gmail]/sent mail": "sent",
    "[gmail]/drafts": "drafts",
    "спам": "spam",
    "удалённые": "trash",
    "удаленные": "trash",
    "корзина": "trash",
    "отправленные": "sent",
    "черновики": "drafts",
    "архив": "archive",
}

# Папки, которые не несут информации о потоках писем: свои же черновики.
SKIP_ROLES = frozenset({"drafts"})


@dataclass(frozen=True, slots=True)
class Folder:
    name: str
    role: str


class MailAccessError(RuntimeError):
    """Нет доступа к ящику: пустой пароль, отказ сервера, сетевая ошибка."""


def folder_role(name: str, flags: tuple[str, ...]) -> str:
    """ЧИСТАЯ: роль папки по SPECIAL-USE-флагам, иначе по известному имени."""
    for flag in flags or ():
        role = _SPECIAL_USE.get(flag)
        if role:
            return role
    return _BY_NAME.get((name or "").lower(), "other")


@contextmanager
def open_readonly(account, password: str, folder: str = "INBOX") -> Iterator[MailBox]:
    """Соединение с одной папкой в режиме только для чтения.

    Пароль передаётся явным аргументом, а не достаётся из окружения: расшифровка — забота
    вызывающего, и это делает видимым, у кого есть ключ, а у кого нет."""
    box = MailBox(account.imap_host, port=account.imap_port or 993)
    try:
        box.login(account.email, password, initial_folder=None)
    except MailAccessError:
        raise
    except Exception as e:  # noqa: BLE001
        raise MailAccessError(f"не удалось войти в {account.email}: {e}") from e
    try:
        box.folder.set(folder, readonly=True)
        yield box
    finally:
        try:
            box.logout()
        except Exception:  # noqa: BLE001
            pass


def list_folders(account, password: str) -> list[Folder]:
    with open_readonly(account, password) as box:
        return [
            Folder(name=f.name, role=folder_role(f.name, tuple(f.flags or ())))
            for f in box.folder.list()
        ]


def fetch_envelopes(box: MailBox, *, uid_from: int) -> Iterator[MailMessage]:
    """Только заголовки, начиная с UID. UID в IMAP монотонны внутри папки, поэтому диапазон
    ``N:*`` — дешёвый инкремент без повторного скана."""
    yield from box.fetch(
        f"UID {uid_from}:*", headers_only=True, mark_seen=False, bulk=True
    )


def fetch_bodies(box: MailBox, uids: list[str]) -> Iterator[MailMessage]:
    if not uids:
        return
    yield from box.fetch(mark_seen=False, bulk=True, uid_list=uids)
