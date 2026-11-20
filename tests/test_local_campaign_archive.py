from __future__ import annotations

import json
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest

from coc_runner.infrastructure.local_campaign_archive import (
    CampaignArchiveError,
    create_campaign_backup,
    export_campaign_bundle,
    import_campaign_bundle,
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


def test_restore_backup_from_before_local_ai_preferences_were_added(tmp_path: Path) -> None:
    from sqlalchemy.schema import CreateTable
    from sqlalchemy.dialects.sqlite import dialect
    from coc_runner.infrastructure.models import LocalAIConfigurationRecord
    path = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(str(CreateTable(LocalAIConfigurationRecord.__table__).compile(dialect=dialect())))
        db.execute("UPDATE sessions SET keeper_secret='newer' WHERE id='session-1'")
    restored = restore_campaign_backup(tmp_path, backup.path)
    assert _secret(restored.restored_path) == 'keeper-only-truth'


def test_restore_rejects_unknown_local_ai_preferences_schema(tmp_path: Path) -> None:
    path = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('CREATE TABLE local_ai_configuration (wrong_column TEXT)')
    with pytest.raises(CampaignArchiveError, match='incompatible_schema'):
        restore_campaign_backup(tmp_path, backup.path)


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


def test_archive_operations_reject_aliased_campaign_without_opening_it(tmp_path: Path) -> None:
    independent = _campaign_db(tmp_path / "outside-campaign")
    room = tmp_path / "room"
    db_path = _campaign_db(room)
    backup = create_campaign_backup(room)
    before = independent.read_bytes()
    db_path.unlink()
    db_path.hardlink_to(independent)
    before_names = set(backup.path.parent.iterdir())

    with patch("coc_runner.infrastructure.local_campaign_archive.sqlite3.connect",
               side_effect=AssertionError("An alias must be rejected before any SQLite open")):
        with pytest.raises(CampaignArchiveError, match="unsafe_campaign_path"):
            create_campaign_backup(room)
        with pytest.raises(CampaignArchiveError, match="unsafe_campaign_path"):
            export_campaign_bundle(room, room / "copy.cocsave")
        with pytest.raises(CampaignArchiveError, match="unsafe_campaign_path"):
            restore_campaign_backup(room, backup.path)

    assert independent.read_bytes() == before
    assert db_path.samefile(independent)
    assert not (room / "copy.cocsave").exists()
    assert set(backup.path.parent.iterdir()) == before_names


def test_restore_and_listing_reject_aliased_backup_with_valid_manifest(tmp_path: Path) -> None:
    room = tmp_path / "room"
    campaign = _campaign_db(room)
    backup = create_campaign_backup(room)
    before = campaign.read_bytes()
    outside_link = tmp_path / "outside-backup.sqlite"
    outside_link.hardlink_to(backup.path)

    assert list_campaign_backups(room) == []
    with pytest.raises(CampaignArchiveError, match="unsafe_backup_path"):
        restore_campaign_backup(room, backup.path)

    assert campaign.read_bytes() == before
    assert backup.path.samefile(outside_link)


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


def test_portable_bundle_import_restores_on_new_installation(tmp_path: Path) -> None:
    source_root = tmp_path / "old-installation"
    _campaign_db(source_root)
    bundle_path = tmp_path / "private-save.cocsave"
    assert export_campaign_bundle(source_root, bundle_path) == bundle_path
    with zipfile.ZipFile(bundle_path) as bundle:
        assert set(bundle.namelist()) == {"campaigns.sqlite", "manifest.json"}
        assert "keeper-only-truth" not in bundle.read("manifest.json").decode("utf-8")

    new_root = tmp_path / "new-installation"
    imported = import_campaign_bundle(new_root, bundle_path)
    assert imported.session_count == 1
    assert imported.path.parent == new_root / "local-data" / "backups"
    restored = restore_campaign_backup(new_root, imported.path)
    assert restored.previous_path is None
    assert _secret(restored.restored_path) == "keeper-only-truth"


def test_export_never_overwrites_existing_bundle(tmp_path: Path) -> None:
    _campaign_db(tmp_path)
    bundle_path = tmp_path / "save.cocsave"
    export_campaign_bundle(tmp_path, bundle_path)
    before = bundle_path.read_bytes()
    backup_count = len(list_campaign_backups(tmp_path))
    with pytest.raises(CampaignArchiveError, match="export_path_exists"):
        export_campaign_bundle(tmp_path, bundle_path)
    assert bundle_path.read_bytes() == before
    assert len(list_campaign_backups(tmp_path)) == backup_count


def test_import_is_non_destructive_until_explicit_restore(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    _campaign_db(source_root, secret="backup-secret")
    bundle_path = tmp_path / "transfer.cocsave"
    export_campaign_bundle(source_root, bundle_path)
    target_root = tmp_path / "target"
    target_db = _campaign_db(target_root, secret="current-secret")
    before = target_db.read_bytes()

    imported = import_campaign_bundle(target_root, bundle_path)
    assert target_db.read_bytes() == before
    assert _secret(target_db) == "current-secret"
    restored = restore_campaign_backup(target_root, imported.path)
    assert restored.previous_path is not None
    assert _secret(target_db) == "backup-secret"
    assert _secret(restored.previous_path) == "current-secret"


def test_import_rejects_tampered_or_path_traversal_bundle(tmp_path: Path) -> None:
    source_root = tmp_path / "old-installation"
    _campaign_db(source_root)
    valid_path = tmp_path / "valid.cocsave"
    export_campaign_bundle(source_root, valid_path)
    with zipfile.ZipFile(valid_path) as bundle:
        database_bytes = bundle.read("campaigns.sqlite")
        manifest = json.loads(bundle.read("manifest.json"))

    new_root = tmp_path / "new-installation"
    tampered_path = tmp_path / "tampered.cocsave"
    manifest["sha256"] = "0" * 64
    with zipfile.ZipFile(tampered_path, mode="w", compression=zipfile.ZIP_STORED) as bundle:
        bundle.writestr("campaigns.sqlite", database_bytes)
        bundle.writestr("manifest.json", json.dumps(manifest))
    with pytest.raises(CampaignArchiveError, match="backup_verification_failed"):
        import_campaign_bundle(new_root, tampered_path)

    traversal_path = tmp_path / "traversal.cocsave"
    with zipfile.ZipFile(traversal_path, mode="w", compression=zipfile.ZIP_STORED) as bundle:
        bundle.writestr("../campaigns.sqlite", database_bytes)
        bundle.writestr("manifest.json", json.dumps(manifest))
    with pytest.raises(CampaignArchiveError, match="invalid_bundle"):
        import_campaign_bundle(new_root, traversal_path)
    assert not (new_root / "local-data" / "campaigns.sqlite").exists()
    assert not (new_root / "campaigns.sqlite").exists()


def test_import_rejects_non_zip_file(tmp_path: Path) -> None:
    bundle_path = tmp_path / "invalid.cocsave"
    bundle_path.write_bytes(b"not-a-backup")
    with pytest.raises(CampaignArchiveError, match="invalid_bundle"):
        import_campaign_bundle(tmp_path / "new-installation", bundle_path)


def test_import_rejects_oversized_bundle_without_extracting(tmp_path: Path) -> None:
    _campaign_db(tmp_path)
    bundle_path = tmp_path / "save.cocsave"
    export_campaign_bundle(tmp_path, bundle_path)
    with patch(
        "coc_runner.infrastructure.local_campaign_archive.MAX_BUNDLE_DATABASE_BYTES",
        1,
    ):
        with pytest.raises(CampaignArchiveError, match="bundle_too_large"):
            import_campaign_bundle(tmp_path / "other", bundle_path)
    assert not (tmp_path / "other" / "local-data" / "campaigns.sqlite").exists()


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
