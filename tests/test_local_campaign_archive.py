from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest

from coc_runner.infrastructure.local_campaign_archive import (
    CampaignArchiveError,
    create_campaign_backup,
    list_campaign_backups,
    restore_campaign_backup,
)


def _campaign_db(root: Path, *, secret: str = "keeper-only-truth") -> Path:
    path = root / "local-data" / "campaigns.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript(
            "CREATE TABLE sessions (id TEXT PRIMARY KEY, keeper_secret TEXT NOT NULL);"
            "CREATE TABLE session_snapshots ("
            "id TEXT PRIMARY KEY, session_id TEXT REFERENCES sessions(id));"
            "CREATE TABLE session_role_access ("
            "id TEXT PRIMARY KEY, session_id TEXT REFERENCES sessions(id));"
        )
        connection.execute(
            "INSERT INTO sessions (id, keeper_secret) VALUES (?, ?)",
            ("session-1", secret),
        )
        connection.execute(
            "INSERT INTO session_snapshots (id, session_id) VALUES (?, ?)",
            ("snapshot-1", "session-1"),
        )
        connection.commit()
    return path


def _secret(path: Path) -> str:
    with closing(sqlite3.connect(path)) as connection:
        return str(connection.execute("SELECT keeper_secret FROM sessions").fetchone()[0])


def test_backup_and_restore_preserve_campaign_and_keep_previous_copy(tmp_path: Path) -> None:
    database = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    assert backup.path.parent == tmp_path / "local-data" / "backups"
    assert backup.path.is_file()
    assert backup.session_count == 1
    manifest = json.loads(backup.path.with_suffix(".json").read_text(encoding="utf-8"))
    assert manifest["sha256"] == backup.sha256
    assert manifest["valid_sqlite"] is True
    assert "keeper-only-truth" not in json.dumps(manifest)

    with closing(sqlite3.connect(database)) as connection:
        connection.execute(
            "UPDATE sessions SET keeper_secret = ? WHERE id = ?",
            ("changed-after-backup", "session-1"),
        )
        connection.commit()
    assert _secret(database) == "changed-after-backup"

    restored = restore_campaign_backup(tmp_path, backup.path)
    assert restored.restored_path == database
    assert restored.session_count == 1
    assert restored.previous_path is not None
    assert _secret(database) == "keeper-only-truth"
    assert _secret(restored.previous_path) == "changed-after-backup"
    assert restored.previous_path in {item.path for item in list_campaign_backups(tmp_path)}
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_backup_rejects_missing_or_invalid_campaign(tmp_path: Path) -> None:
    with pytest.raises(CampaignArchiveError, match="no_campaign"):
        create_campaign_backup(tmp_path)
    path = tmp_path / "local-data" / "campaigns.sqlite"
    path.parent.mkdir()
    path.write_bytes(b"not-a-sqlite-database")
    with pytest.raises(CampaignArchiveError, match="invalid_database"):
        create_campaign_backup(tmp_path)
    assert list_campaign_backups(tmp_path) == []


def test_restore_rejects_tampered_backup_and_does_not_change_campaign(tmp_path: Path) -> None:
    database = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    backup.path.with_suffix(".json").write_text("{}", encoding="utf-8")
    before = database.read_bytes()
    with pytest.raises(CampaignArchiveError, match="backup_verification_failed"):
        restore_campaign_backup(tmp_path, backup.path)
    assert database.read_bytes() == before


def test_restore_rejects_outside_path_and_symlink(tmp_path: Path) -> None:
    database = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    outside = tmp_path / "outside.sqlite"
    outside.write_bytes(backup.path.read_bytes())
    before = database.read_bytes()
    with pytest.raises(CampaignArchiveError, match="unsafe_backup_path"):
        restore_campaign_backup(tmp_path, outside)

    linked = backup.path.parent / "campaigns-linked.sqlite"
    try:
        linked.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this host")
    with pytest.raises(CampaignArchiveError, match="unsafe_backup_path"):
        restore_campaign_backup(tmp_path, linked)
    assert database.read_bytes() == before


def test_restore_rejects_unsettled_sqlite_journal_and_schema_mismatch(tmp_path: Path) -> None:
    database = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    journal = Path(f"{database}-wal")
    journal.write_bytes(b"pending")
    before = database.read_bytes()
    with pytest.raises(CampaignArchiveError, match="pending_sqlite_journal"):
        restore_campaign_backup(tmp_path, backup.path)
    assert database.read_bytes() == before
    journal.unlink()

    with closing(sqlite3.connect(database)) as connection:
        connection.execute("CREATE TABLE later_version (id TEXT PRIMARY KEY)")
        connection.commit()
    with pytest.raises(CampaignArchiveError, match="incompatible_schema"):
        restore_campaign_backup(tmp_path, backup.path)


def test_restore_can_replace_corrupt_current_db_after_preserving_raw_copy(tmp_path: Path) -> None:
    database = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    database.write_bytes(b"broken-current-save")
    restored = restore_campaign_backup(tmp_path, backup.path)
    assert restored.previous_path is not None
    assert restored.previous_path.name.startswith("quarantine-")
    assert restored.previous_path.read_bytes() == b"broken-current-save"
    assert _secret(database) == "keeper-only-truth"


def test_restore_can_recreate_missing_campaign(tmp_path: Path) -> None:
    database = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    database.unlink()
    restored = restore_campaign_backup(tmp_path, backup.path)
    assert restored.previous_path is None
    assert _secret(database) == "keeper-only-truth"


def test_restore_replace_failure_keeps_current_campaign(tmp_path: Path) -> None:
    database = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    before = database.read_bytes()
    with patch(
        "coc_runner.infrastructure.local_campaign_archive.os.replace",
        side_effect=PermissionError("file in use"),
    ):
        with pytest.raises(CampaignArchiveError, match="restore_failed"):
            restore_campaign_backup(tmp_path, backup.path)
    assert database.read_bytes() == before
    assert _secret(database) == "keeper-only-truth"


def test_campaign_path_symlink_is_rejected(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    database = _campaign_db(source_root)
    linked_root = tmp_path / "linked"
    linked_root.mkdir()
    try:
        (linked_root / "local-data").symlink_to(database.parent, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this host")
    with pytest.raises(CampaignArchiveError, match="unsafe_campaign_path"):
        create_campaign_backup(linked_root)
