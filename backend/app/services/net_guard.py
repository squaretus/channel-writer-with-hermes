from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeUrlError(ValueError):
    pass


_BLOCKED_HOSTNAMES = {"localhost", "ip6-localhost", "ip6-loopback"}
_BLOCKED_SUFFIXES = (".internal", ".local", ".localhost")


def _ip_is_blocked(ip: ipaddress._BaseAddress) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _parse(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeUrlError(f"схема {parsed.scheme or '—'} запрещена (только http/https)")
    host = parsed.hostname
    if not host:
        raise UnsafeUrlError("в url отсутствует хост")
    return host, host.lower()


def _check_hostname(host_l: str) -> None:
    if host_l in _BLOCKED_HOSTNAMES or host_l.endswith(_BLOCKED_SUFFIXES):
        raise UnsafeUrlError(f"хост {host_l} указывает во внутреннюю сеть")


def _check_addrs(host: str, addrs: list[str]) -> None:
    for addr in addrs:
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if _ip_is_blocked(ip):
            raise UnsafeUrlError(f"хост {host} резолвится в приватный адрес {addr}")


def assert_public_url(url: str) -> None:
    """Блокирует SSRF: запрещает не-http(s), loopback/private/link-local/reserved адреса и
    внутренние имена. IP-литерал проверяется напрямую; хост — через синхронный DNS-резолв."""
    host, host_l = _parse(url)
    _check_hostname(host_l)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _ip_is_blocked(ip):
            raise UnsafeUrlError(f"адрес {host} приватный/loopback")
        return
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise UnsafeUrlError(f"не удалось разрешить хост {host}: {e}")
    _check_addrs(host, [info[4][0] for info in infos])


async def assert_public_url_async(url: str) -> None:
    """Асинхронный вариант assert_public_url: DNS-резолв через loop.getaddrinfo (не блокирует loop)."""
    host, host_l = _parse(url)
    _check_hostname(host_l)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _ip_is_blocked(ip):
            raise UnsafeUrlError(f"адрес {host} приватный/loopback")
        return
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise UnsafeUrlError(f"не удалось разрешить хост {host}: {e}")
    _check_addrs(host, [info[4][0] for info in infos])
