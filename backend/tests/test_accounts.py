"""Тесты гигиены бандлов при удалении аккаунта (pure, без БД)."""
from app.config import settings
from app.services.accounts import _cleanup_bundle


def test_cleanup_removes_bundle_inside_root(tmp_path, monkeypatch):
    """Каталог бандла внутри BUNDLES_DIR удаляется вместе с секретами"""
    root = tmp_path / "bundles"
    root.mkdir()
    monkeypatch.setattr(settings, "bundles_dir", str(root))
    d = root / "242003537"
    d.mkdir()
    (d / "242003537_telethon.session").write_text("secret")
    _cleanup_bundle(str(d))
    assert not d.exists()


def test_cleanup_keeps_dir_outside_root(tmp_path, monkeypatch):
    """Смонтированный /parse_tg (вне BUNDLES_DIR) не трогаем"""
    root = tmp_path / "bundles"
    root.mkdir()
    monkeypatch.setattr(settings, "bundles_dir", str(root))
    outside = tmp_path / "parse_tg"
    outside.mkdir()
    (outside / "creds.json").write_text("keep")
    _cleanup_bundle(str(outside))
    assert outside.exists(), "бандл вне BUNDLES_DIR удалять нельзя"


def test_cleanup_never_removes_root_itself(tmp_path, monkeypatch):
    """Сам корень BUNDLES_DIR не сносим (только подкаталоги аккаунтов)"""
    root = tmp_path / "bundles"
    root.mkdir()
    monkeypatch.setattr(settings, "bundles_dir", str(root))
    _cleanup_bundle(str(root))
    assert root.exists()
