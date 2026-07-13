"""SSRF-гард net_guard: блок приватных/loopback/link-local адресов и не-http(s) схем.

Проверяем на IP-литералах (без DNS) и на именах-исключениях — сети нет.
"""
import pytest

from app.services.net_guard import UnsafeUrlError, assert_public_url


def test_публичный_ip_литерал_проходит():
    assert_public_url("https://8.8.8.8/path")
    assert_public_url("http://1.1.1.1")


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/",
    "http://169.254.169.254/latest/meta-data/",
    "http://10.0.0.5:5432",
    "http://192.168.1.1",
    "http://172.16.0.9",
    "http://0.0.0.0",
    "http://[::1]/",
    "http://[fe80::1]/",
])
def test_приватные_и_loopback_ip_отклоняются(url):
    with pytest.raises(UnsafeUrlError):
        assert_public_url(url)


@pytest.mark.parametrize("url", [
    "http://localhost/",
    "http://db.internal/",
    "http://qdrant.local/",
])
def test_внутренние_имена_отклоняются(url):
    with pytest.raises(UnsafeUrlError):
        assert_public_url(url)


@pytest.mark.parametrize("url", [
    "file:///etc/passwd",
    "ftp://example.com/x",
    "gopher://x",
    "//no-scheme",
])
def test_не_http_схемы_отклоняются(url):
    with pytest.raises(UnsafeUrlError):
        assert_public_url(url)


def test_пустой_хост_отклоняется():
    with pytest.raises(UnsafeUrlError):
        assert_public_url("http://")
