from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path
from typing import IO, Any
from unittest.mock import patch
from uuid import UUID

import pytest

from coc_runner.infrastructure import local_campaign_archive as archive_module
from coc_runner.application.session_service import SessionService
from coc_runner.domain.models import CreateCheckpointRequest, SessionStartRequest
from coc_runner.infrastructure.database import Base, Database
from coc_runner.infrastructure.local_campaign_archive import (
    CampaignArchiveError,
    create_campaign_backup,
    export_campaign_bundle,
    import_campaign_bundle,
    list_campaign_backups,
    restore_campaign_backup,
)
from coc_runner.infrastructure.models import (
    SessionCheckpointRecord, SessionRecord, SessionRoleAccessRecord, SessionSnapshotRecord,
)
from coc_runner.infrastructure.repositories import SqlAlchemySessionRepository
from tests.helpers import make_participant, make_scenario


def _campaign_db(root: Path, *, secret: str = "keeper-only-truth") -> Path:
    path = root / "local-data" / "campaigns.sqlite"
    database = Database(f"sqlite:///{path.as_posix()}")
    try:
        Base.metadata.create_all(database.engine, tables=[SessionRecord.__table__, SessionSnapshotRecord.__table__,
                                 SessionRoleAccessRecord.__table__, SessionCheckpointRecord.__table__])
        repository = SqlAlchemySessionRepository(database.session_factory)
        service = SessionService(repository)
        service.start_session(SessionStartRequest.model_validate({
            "session_id": "session-1", "keeper_name": "主持人",
            "participants": [make_participant("investigator-1", "Investigator")],
            "scenario": make_scenario(clues=[{"title": "Keeper finding", "text": secret}]),
        }))
        initial = repository.get("session-1")
        assert initial is not None
        service.create_checkpoint(initial.session_id, CreateCheckpointRequest(label="Opening", operator_id=initial.keeper_id))
    finally:
        database.engine.dispose()
    return path


def _secret(path: Path) -> str:
    with closing(sqlite3.connect(path)) as connection:
        raw, = connection.execute("SELECT session_json FROM sessions").fetchone()
        return str(json.loads(raw)["scenario"]["clues"][0]["text"])


def _change_secret(connection: sqlite3.Connection, secret: str) -> None:
    connection.execute("UPDATE sessions SET session_json = json_set(session_json, '$.scenario.clues[0].text', ?)", (secret,))


def test_restore_backup_from_before_local_ai_preferences_were_added(tmp_path: Path) -> None:
    from sqlalchemy.schema import CreateTable
    from sqlalchemy.dialects.sqlite import dialect
    from coc_runner.infrastructure.models import LocalAIConfigurationRecord
    path = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(str(CreateTable(LocalAIConfigurationRecord.__table__).compile(dialect=dialect())))
        _change_secret(db, "newer")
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
        _change_secret(connection, "changed-after-backup")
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


@pytest.mark.parametrize("change", [
    "UPDATE sessions SET session_json = '{'",
    "UPDATE sessions SET session_json = '{}'",
    "UPDATE sessions SET status = 'completed'",
    "UPDATE sessions SET current_version = current_version + 1",
    "UPDATE session_snapshots SET session_json = '{'",
    "UPDATE session_snapshots SET session_id = 'wrong-case'",
    "UPDATE session_checkpoints SET snapshot_json = '{}'",
    "UPDATE session_checkpoints SET source_session_version = source_session_version + 1",
])
def test_unreadable_payload_is_rejected_even_with_valid_sqlite_and_manifest(tmp_path: Path, change: str) -> None:
    database = _campaign_db(tmp_path)
    backup = create_campaign_backup(tmp_path)
    with closing(sqlite3.connect(backup.path)) as db, db:
        db.execute(change)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    manifest_path = backup.path.with_suffix('.json')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    content = backup.path.read_bytes()
    manifest.update(size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    before = database.read_bytes()
    old_files = set(backup.path.parent.iterdir())
    assert list_campaign_backups(tmp_path) == []
    with pytest.raises(CampaignArchiveError, match='^invalid_session_payload$'):
        restore_campaign_backup(tmp_path, backup.path)
    assert database.read_bytes() == before and set(backup.path.parent.iterdir()) == old_files
    assert not list(database.parent.glob('.campaigns-restore-*'))

    archive = tmp_path/'unreadable.cocsave'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_STORED) as bundle:
        bundle.writestr('campaigns.sqlite', content)
        bundle.writestr('manifest.json', json.dumps(manifest))
    with pytest.raises(CampaignArchiveError, match='^invalid_session_payload$'):
        import_campaign_bundle(tmp_path, archive)
    assert database.read_bytes() == before and set(backup.path.parent.iterdir()) == old_files


def test_unreadable_live_campaign_cannot_be_exported_and_can_be_quarantined(tmp_path: Path) -> None:
    database = _campaign_db(tmp_path)
    good = create_campaign_backup(tmp_path)
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("UPDATE sessions SET session_json = '{'")
    unusable = database.read_bytes()
    archive = tmp_path/'not-playable.cocsave'
    with pytest.raises(CampaignArchiveError, match='^invalid_session_payload$'):
        export_campaign_bundle(tmp_path, archive)
    assert not archive.exists() and database.read_bytes() == unusable
    assert [item.path for item in list_campaign_backups(tmp_path)] == [good.path]

    restored = restore_campaign_backup(tmp_path, good.path)
    assert restored.previous_path is not None and restored.previous_path.name.startswith('quarantine-')
    assert restored.previous_path.read_bytes() == unusable
    assert restored.previous_path not in {item.path for item in list_campaign_backups(tmp_path)}
    assert _secret(database) == 'keeper-only-truth'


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
        assert bundle.getinfo("campaigns.sqlite").compress_type == zipfile.ZIP_STORED
        assert "keeper-only-truth" not in bundle.read("manifest.json").decode("utf-8")

    new_root = tmp_path / "new-installation"
    imported = import_campaign_bundle(new_root, bundle_path)
    assert imported.session_count == 1
    assert imported.path.parent == new_root / "local-data" / "backups"
    restored = restore_campaign_backup(new_root, imported.path)
    assert restored.previous_path is None
    assert _secret(restored.restored_path) == "keeper-only-truth"


def test_deep_installations_can_export_import_and_restore_verified_campaigns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Model Windows installations with legacy path limits, even on hosts that
    # enable extended paths. Neither the destination nor SQLite needs a long path.
    test_root = tmp_path.resolve()
    padding = 173 - len(str(test_root))
    if padding < 6:
        pytest.skip("Test base directory already too deep for the constrained fixture")
    source_root = test_root / ("团务存档-" + "a" * padding)
    target_root = test_root / ("团务存档-" + "b" * padding)
    source_db = _campaign_db(source_root, secret="backup-secret")
    target_db = _campaign_db(target_root, secret="current-secret")
    originals = [source_db.read_bytes(), target_db.read_bytes()]
    open_file = Path.open

    def limited_open(path: Path, mode: str = "r", *args: Any, **kwargs: Any) -> IO[Any]:
        if mode == "x" and len(str(path)) >= 260:
            raise FileNotFoundError(2, "Windows legacy path limit", str(path))
        return open_file(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", limited_open)
    bundle = export_campaign_bundle(source_root, test_root / "迁移备份.cocsave")
    imported = import_campaign_bundle(target_root, bundle)
    assert [source_db.read_bytes(), target_db.read_bytes()] == originals
    assert list_campaign_backups(target_root) == [imported]
    restored = restore_campaign_backup(target_root, imported.path)
    assert restored.previous_path is not None
    assert restored.previous_path.read_bytes() == originals[1]
    assert _secret(restored.restored_path) == "backup-secret"
    assert source_db.read_bytes() == originals[0]
    assert not list((source_root / "local-data/backups").glob(".*.tmp"))
    assert not list((target_root / "local-data/backups").glob(".*.tmp"))


def test_manifest_staging_does_not_remove_a_file_it_did_not_create(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    database = _campaign_db(tmp_path)
    folder = tmp_path / "local-data" / "backups"
    folder.mkdir()
    fixed = UUID("9daa56da-4686-4bfd-bfb8-f7ed9c9d7335")
    occupied_staging = folder / f".meta-{fixed.hex}.tmp"
    occupied_staging.write_bytes(b"unrelated file")
    before = database.read_bytes()
    monkeypatch.setattr(archive_module, "uuid4", lambda: fixed)

    with pytest.raises(CampaignArchiveError, match="backup_failed"):
        create_campaign_backup(tmp_path)

    assert occupied_staging.read_bytes() == b"unrelated file"
    assert list(folder.iterdir()) == [occupied_staging]
    assert database.read_bytes() == before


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


def _compact_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    database = _campaign_db(tmp_path / "source")
    monkeypatch.setattr(archive_module, "MAX_BUNDLE_DATABASE_BYTES", database.stat().st_size // 2)
    path = tmp_path / "long-campaign.cocsave"
    assert export_campaign_bundle(database.parents[1], path) == path
    return database, path


def test_compact_bundle_restores_identical_database_and_privacy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database, path = _compact_fixture(tmp_path, monkeypatch)
    before = database.read_bytes()
    with zipfile.ZipFile(path) as bundle:
        compressed = bundle.getinfo("campaigns.sqlite")
        assert compressed.compress_type == zipfile.ZIP_DEFLATED
        assert compressed.compress_size < archive_module.MAX_BUNDLE_DATABASE_BYTES < compressed.file_size
        manifest = json.loads(bundle.read("manifest.json"))
        assert manifest["bundle_format"] == archive_module.COMPACT_BUNDLE_FORMAT
        assert manifest["size_bytes"] == len(before)
        assert bundle.getinfo("manifest.json").compress_type == zipfile.ZIP_STORED
        assert "keeper-only-truth" not in json.dumps(manifest)

    target = tmp_path / "target"
    imported = import_campaign_bundle(target, path)
    assert json.loads(imported.path.with_suffix(".json").read_text(encoding="utf-8"))["format"] == archive_module.ARCHIVE_FORMAT
    restored = restore_campaign_backup(target, imported.path)
    assert database.read_bytes() == before
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as source, closing(
        sqlite3.connect(restored.restored_path.as_uri() + "?mode=ro", uri=True)
    ) as copy:
        assert list(copy.iterdump()) == list(source.iterdump())
        assert copy.execute("PRAGMA foreign_key_check").fetchall() == []
        assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


@pytest.mark.parametrize("case,reason", [
    ("expanded", "bundle_too_large"),
    ("packed", "bundle_too_large"),
    ("container", "bundle_too_large"),
    ("directory", "invalid_bundle"),
    ("space", "insufficient_archive_space"),
    ("unversioned", "invalid_bundle"),
    ("wrong_size", "backup_verification_failed"),
    ("wrong_hash", "backup_verification_failed"),
    ("compressed_manifest", "invalid_bundle"),
    ("unsupported_codec", "invalid_bundle"),
    ("oversize_integer", "invalid_bundle"),
])
def test_compact_bundle_rejection_never_replaces_current_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, reason: str,
) -> None:
    original, path = _compact_fixture(tmp_path, monkeypatch)
    target = tmp_path / "target"
    local = _campaign_db(target, secret="current-keeper-only-record")
    before = local.read_bytes()
    with zipfile.ZipFile(path) as bundle:
        db_entry = bundle.getinfo("campaigns.sqlite")
        saved_manifest = json.loads(bundle.read("manifest.json"))
        saved_database = bundle.read(db_entry)
    if case == "expanded":
        monkeypatch.setattr(archive_module, "MAX_EXPANDED_BUNDLE_DATABASE_BYTES", db_entry.file_size - 1)
    elif case == "packed":
        monkeypatch.setattr(archive_module, "MAX_BUNDLE_DATABASE_BYTES", db_entry.compress_size - 1)
    elif case == "container":
        monkeypatch.setattr(archive_module, "MAX_BUNDLE_CONTAINER_BYTES", path.stat().st_size - 1)
    elif case == "directory":
        monkeypatch.setattr(archive_module, "MAX_BUNDLE_DIRECTORY_BYTES", 1)
    elif case == "space":
        usage = type(shutil.disk_usage(tmp_path))(total=1, used=0, free=1)
        monkeypatch.setattr(archive_module.shutil, "disk_usage", lambda _: usage)
    else:
        if case == "unversioned":
            saved_manifest.pop("bundle_format")
        elif case == "wrong_size":
            saved_manifest["size_bytes"] = db_entry.file_size + 1
        elif case == "wrong_hash":
            saved_manifest["sha256"] = "0" * 64
        manifest_text = json.dumps(saved_manifest) if case != "oversize_integer" else '{"size_bytes":' + '9' * 5000 + '}'
        with zipfile.ZipFile(path, mode="w") as bundle:
            codec = zipfile.ZIP_BZIP2 if case == "unsupported_codec" else zipfile.ZIP_DEFLATED
            bundle.writestr("campaigns.sqlite", saved_database, compress_type=codec, compresslevel=3)
            codec = zipfile.ZIP_DEFLATED if case == "compressed_manifest" else zipfile.ZIP_STORED
            bundle.writestr("manifest.json", manifest_text, compress_type=codec)
    with pytest.raises(CampaignArchiveError, match=f"^{reason}$"):
        import_campaign_bundle(target, path)
    assert local.read_bytes() == before
    assert _secret(original) == "keeper-only-truth"
    assert not list((target / "local-data" / "backups").glob("*"))


def test_compact_restore_checks_space_for_stage_and_replaced_save(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, path = _compact_fixture(tmp_path, monkeypatch)
    target = tmp_path / "target"
    local = _campaign_db(target, secret="current-keeper-only-record")
    before = local.read_bytes()
    imported = import_campaign_bundle(target, path)
    usage = type(shutil.disk_usage(tmp_path))(total=imported.size_bytes, used=0, free=imported.size_bytes)
    monkeypatch.setattr(archive_module.shutil, "disk_usage", lambda _: usage)
    with pytest.raises(CampaignArchiveError, match="insufficient_archive_space"):
        restore_campaign_backup(target, imported.path)
    assert local.read_bytes() == before
    assert list(local.parent.glob(".campaigns-restore-*")) == []


def test_oversize_export_leaves_source_and_backup_directory_intact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = _campaign_db(tmp_path)
    before = source.read_bytes()
    path = tmp_path / "oversize.cocsave"
    monkeypatch.setattr(archive_module, "MAX_EXPANDED_BUNDLE_DATABASE_BYTES", len(before) - 1)
    with pytest.raises(CampaignArchiveError, match="bundle_too_large"):
        export_campaign_bundle(tmp_path, path)
    assert source.read_bytes() == before
    assert not path.exists()
    assert not (tmp_path / "local-data" / "backups").exists()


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


def test_a_backup_never_carries_the_key_of_the_chat_bot(tmp_path: Path) -> None:
    from coc_runner.application.chat_runner import ChatConfiguration
    from coc_runner.infrastructure.chat_settings_repository import SqlAlchemyChatSettings
    from coc_runner.infrastructure.database import Database

    path = _campaign_db(tmp_path)
    database = Database(f"sqlite:///{path.as_posix()}")
    database.create_all()
    kept = SqlAlchemyChatSettings(database.session_factory)
    kept.configure(ChatConfiguration(kind="official", app_id="102", secret="do-not-take-me-along"))
    database.engine.dispose()
    backup = create_campaign_backup(tmp_path).path
    assert b"do-not-take-me-along" in path.read_bytes() and b"do-not-take-me-along" not in backup.read_bytes()
    bundle = export_campaign_bundle(tmp_path, tmp_path / "out.cocsave")
    assert b"do-not-take-me-along" not in bundle.read_bytes()
