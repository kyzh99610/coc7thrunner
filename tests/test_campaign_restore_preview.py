from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from shutil import copyfile

import pytest

from coc_runner.infrastructure.campaign_database_use import CAMPAIGN_USE_FILE
from coc_runner.infrastructure.local_campaign_archive import (
    CampaignArchiveError, create_campaign_backup, export_campaign_bundle, prepare_campaign_restore,
)
from coc_runner.internal_local_launcher import _campaign_restore_confirmation_text
from tests.test_local_campaign_archive import _campaign_db, _change_secret, _secret


def _retitle(path: Path, title: str) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE sessions SET session_json=json_set(session_json,'$.scenario.title',?)", (title,))


def _contents(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*")
            if path.is_file() and path.name != CAMPAIGN_USE_FILE}


@pytest.mark.parametrize("portable", [False, True])
def test_preview_knows_the_backup_and_cancel_leaves_no_extracted_save(tmp_path: Path, portable: bool) -> None:
    root = tmp_path / "campaign"
    db = _campaign_db(root, secret="keeper-secret-not-in-preview")
    _retitle(db, "潮归：旧灯塔")
    selected = export_campaign_bundle(root, tmp_path / "保留.cocsave") if portable else create_campaign_backup(root).path
    _retitle(db, "当前的码头记录")
    before = _contents(root)
    with prepare_campaign_restore(root, selected) as preview:
        assert preview.source_name == selected.name
        assert preview.session_count == preview.current_session_count == 1 and preview.current_exists
        assert preview.recent_scenario_titles == ("潮归：旧灯塔",)
        message = _campaign_restore_confirmation_text(preview)
        assert "已校验：" in message and "恢复后将有 1 个会话" in message and "潮归：旧灯塔" in message
        assert "keeper-secret-not-in-preview" not in message
        assert db.read_bytes() == before["local-data/campaigns.sqlite"]
    assert _contents(root) == before
    assert not list((root / "local-data").glob(".restore-preview-*"))
    with pytest.raises(CampaignArchiveError, match="restore_preview_expired"):
        preview.restore()


@pytest.mark.parametrize("portable", [False, True])
def test_confirm_restores_exact_preview_once_and_preserves_replaced_progress(tmp_path: Path, portable: bool) -> None:
    root = tmp_path / "campaign"
    db = _campaign_db(root, secret="backed-up-investigation")
    selected = export_campaign_bundle(root, tmp_path / "source.cocsave") if portable else create_campaign_backup(root).path
    with closing(sqlite3.connect(db)) as conn, conn:
        _change_secret(conn, "current-investigation")
    with prepare_campaign_restore(root, selected) as preview:
        result = preview.restore()
        with pytest.raises(CampaignArchiveError, match="restore_preview_expired"):
            preview.restore()
    assert result.previous_path is not None and result.session_count == 1
    assert _secret(result.restored_path) == "backed-up-investigation"
    assert _secret(result.previous_path) == "current-investigation"
    assert not list((root / "local-data").glob(".restore-preview-*"))


@pytest.mark.parametrize("portable", [False, True])
def test_changed_backup_or_current_save_requires_a_new_preview(tmp_path: Path, portable: bool) -> None:
    root = tmp_path / "campaign"
    db = _campaign_db(root, secret="verified-backup")
    selected = export_campaign_bundle(root, tmp_path / "old.cocsave") if portable else create_campaign_backup(root).path
    with closing(sqlite3.connect(db)) as conn, conn:
        _change_secret(conn, "last-known-current-save")
    other = export_campaign_bundle(root, tmp_path / "other.cocsave") if portable else create_campaign_backup(root).path
    before = db.read_bytes()
    with prepare_campaign_restore(root, selected) as preview:
        copyfile(other, selected)
        with pytest.raises(CampaignArchiveError, match="backup_changed_after_preview"):
            preview.restore()
        assert db.read_bytes() == before
    with prepare_campaign_restore(root, other) as preview:
        with closing(sqlite3.connect(db)) as conn, conn:
            _change_secret(conn, "still-playing-after-the-dialog-opened")
        changed = {path: value for path, value in _contents(root).items() if "/.restore-preview-" not in path}
        with pytest.raises(CampaignArchiveError, match="campaign_changed_after_preview"):
            preview.restore()
    assert _secret(db) == "still-playing-after-the-dialog-opened"
    assert _contents(root) == changed
    assert not list((root / "local-data").glob(".restore-preview-*"))


def test_first_restore_on_new_install_can_preview_without_creating_campaign(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _campaign_db(source)
    bundle = export_campaign_bundle(source, tmp_path / "travel.cocsave")
    target = tmp_path / "fresh-install"
    with prepare_campaign_restore(target, bundle) as preview:
        assert not preview.current_exists and preview.current_session_count is None
        assert not (target / "local-data" / "campaigns.sqlite").exists()
        message = _campaign_restore_confirmation_text(preview)
        assert "当前本地团目录还没有本地团存档" in message and "不会修改备份文件" in message
        restored = preview.restore()
    assert restored.previous_path is None and restored.session_count == 1
    assert restored.restored_path.is_file()


def test_invalid_bundle_is_rejected_before_a_confirmation_can_be_shown(tmp_path: Path) -> None:
    root = tmp_path / "campaign"
    db = _campaign_db(root)
    invalid = tmp_path / "invalid.cocsave"
    invalid.write_bytes(b"invalid archive fixture")
    before = db.read_bytes()
    with pytest.raises(CampaignArchiveError, match="invalid_bundle"):
        with prepare_campaign_restore(root, invalid):
            pytest.fail("Preparation should not return a confirmation for an invalid backup")
    assert db.read_bytes() == before
    assert not list((root / "local-data").glob(".restore-preview-*"))


def test_corrupt_current_is_reported_and_preserved_for_recovery(tmp_path: Path) -> None:
    db = _campaign_db(tmp_path)
    selected = create_campaign_backup(tmp_path).path
    corrupt_bytes = b"unreadable current campaign fixture"
    db.write_bytes(corrupt_bytes)
    with prepare_campaign_restore(tmp_path, selected) as preview:
        assert preview.current_exists and preview.current_session_count is None
        assert "无法完整读取" in _campaign_restore_confirmation_text(preview)
        restored = preview.restore()
    assert restored.previous_path is not None
    assert restored.previous_path.read_bytes() == corrupt_bytes
    assert _secret(db) == "keeper-only-truth"
