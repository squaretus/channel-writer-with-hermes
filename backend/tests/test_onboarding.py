"""Тесты онбординга бандла (pure): валидация файлов, ref, раскладка. Без сети."""
import json

import pytest

from app.services import onboarding
from app.telegram.bundle import load_bundle

_SQLITE = b"SQLite format 3\x00" + b"\x00" * 32


def _creds(**over) -> bytes:
    base = {"app_id": 123, "app_hash": "abc", "id": 242003537, "username": "circletus"}
    base.update(over)
    return json.dumps(base).encode("utf-8")


def test_parse_creds_ok():
    """Валидный json с app_id/app_hash → dict"""
    data = onboarding.parse_creds(_creds())
    assert data["app_id"] == 123 and data["app_hash"] == "abc"


def test_parse_creds_rejects_non_json():
    """Битые байты (невалидный UTF-8) → BundleError"""
    with pytest.raises(onboarding.BundleError):
        onboarding.parse_creds(b"\xff\xfe\x00\x01")


def test_parse_creds_requires_app_credentials():
    """Нет app_id/app_hash → BundleError (это не бандл аккаунта)"""
    with pytest.raises(onboarding.BundleError):
        onboarding.parse_creds(json.dumps({"username": "x"}).encode())


def test_is_telethon_session_by_sqlite_magic():
    """Сессия Telethon — SQLite; чужой файл отсекается"""
    assert onboarding.is_telethon_session(_SQLITE) is True
    assert onboarding.is_telethon_session(b"not a session") is False


def test_derive_ref_prefers_id_then_filename():
    """ref берётся из id кредов; при отсутствии — из имени файла"""
    assert onboarding.derive_ref({"id": 242003537}, "whatever.json") == "242003537"
    assert onboarding.derive_ref({"user_id": 777}, "x.json") == "777"
    assert onboarding.derive_ref({}, "242003537.json") == "242003537"


def test_derive_ref_empty_raises():
    """Ни id, ни имени файла → BundleError"""
    with pytest.raises(onboarding.BundleError):
        onboarding.derive_ref({}, "")


def test_default_label_falls_back():
    """Метка по умолчанию: username → имя → acc <ref>"""
    assert onboarding.default_label({"username": "circletus"}, "1") == "circletus"
    assert onboarding.default_label({"first_name": "Паша"}, "1") == "Паша"
    assert onboarding.default_label({}, "242003537") == "acc 242003537"


def test_store_bundle_writes_names_that_load_bundle_reads(tmp_path):
    """Раскладка бандла совместима с load_bundle (<ref>.json + <ref>_telethon.session)"""
    creds = _creds(proxy=[3, "1.2.3.4", 1080, True, "u", "p"])
    bundle_dir = onboarding.store_bundle(
        str(tmp_path), "242003537",
        creds_raw=creds, session_raw=_SQLITE,
        extras={"242003537_tdata.zip": b"PK\x03\x04zip"},
    )
    b = load_bundle(bundle_dir, "242003537")
    assert b["api_id"] == 123 and b["api_hash"] == "abc"
    assert b["proxy"]["addr"] == "1.2.3.4"
    # extras сохранены рядом
    import os
    assert "242003537_tdata.zip" in os.listdir(bundle_dir)


def test_store_bundle_strips_path_traversal(tmp_path):
    """Имя extra-файла не может вылезти из каталога бандла"""
    bundle_dir = onboarding.store_bundle(
        str(tmp_path), "1", creds_raw=_creds(), session_raw=_SQLITE,
        extras={"../../evil.txt": b"x"},
    )
    import os
    assert "evil.txt" in os.listdir(bundle_dir)
    assert not (tmp_path / "evil.txt").exists()
