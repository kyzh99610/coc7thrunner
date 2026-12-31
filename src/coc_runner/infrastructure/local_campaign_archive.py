from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import struct
import zipfile
import zlib
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO, Callable, Iterator
from uuid import uuid4

from coc_runner.infrastructure.campaign_database_use import (
    CampaignDatabaseUseError, campaign_database_use,
)
from coc_runner.infrastructure.database import require_independent_sqlite_file


ARCHIVE_FORMAT = "coc7thrunner-local-campaign-v1"
COMPACT_BUNDLE_FORMAT = "coc7thrunner-compact-bundle-v2"
REQUIRED_TABLES = frozenset({"sessions", "session_snapshots", "session_role_access"})
MAX_BUNDLE_DATABASE_BYTES = 512 * 1024 * 1024
MAX_EXPANDED_BUNDLE_DATABASE_BYTES = 2 * 1024 * 1024 * 1024
MAX_BUNDLE_MANIFEST_BYTES = 16 * 1024
MAX_BUNDLE_CONTAINER_BYTES = MAX_BUNDLE_DATABASE_BYTES + MAX_BUNDLE_MANIFEST_BYTES + 128 * 1024
MAX_BUNDLE_DIRECTORY_BYTES = 4 * 1024
BUNDLE_BLOCK_BYTES = 1024 * 1024
AUTOMATIC_BACKUPS_KEPT = 10
_AUTOMATIC_PREFIX = "campaigns-auto"
_ZIP_DIRECTORY_TRAILER = struct.Struct("<4s4H2IH")
_DETACHED_CREDENTIAL_TABLE = "campaign_restore_role_credentials"
_DETACHED_CREDENTIAL_SQL = f"""CREATE TABLE {_DETACHED_CREDENTIAL_TABLE} (
    session_id TEXT NOT NULL,
    access_fingerprint TEXT NOT NULL,
    role TEXT NOT NULL,
    secret_hex TEXT NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (session_id, access_fingerprint, role)
)"""


class CampaignArchiveError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CampaignBackup:
    path: Path
    sha256: str
    size_bytes: int
    session_count: int


@dataclass(frozen=True, slots=True)
class CampaignRestore:
    restored_path: Path
    previous_path: Path | None
    session_count: int


@dataclass(frozen=True, slots=True)
class CampaignRestorePreview:
    source_name: str
    session_count: int
    recent_scenario_titles: tuple[str, ...]
    current_exists: bool
    current_session_count: int | None
    restore: Callable[[], CampaignRestore] = field(repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class _DatabaseCheck:
    schema_signature: str
    session_count: int
    schema_without_credentials: str
    credential_table_sql: str | None
    workcopy_table_sql: str | None
    local_ai_table_sql: str | None = None
    character_tables: tuple[tuple[str, str], ...] = ()
    review_workcopy_table_sql: str | None = None
    action_workcopy_table_sql: str | None = None
    detached_credential_table: bool = False


@dataclass(frozen=True, slots=True)
class _RestoreTarget:
    sha256: str | None
    check: _DatabaseCheck | None
    playable: bool


def _require_independent_archive_file(path: Path, *, error: str) -> None:
    try:
        require_independent_sqlite_file(path)
    except (OSError, ValueError) as exc:
        raise CampaignArchiveError(error) from exc


def _campaign_paths(project_root: Path) -> tuple[Path, Path]:
    root = project_root.resolve()
    local_dir = root / "local-data"
    backups_dir = local_dir / "backups"
    campaign_db = local_dir / "campaigns.sqlite"
    if (
        local_dir.is_symlink()
        or backups_dir.is_symlink()
        or campaign_db.is_symlink()
        or local_dir.resolve() != local_dir
        or backups_dir.resolve() != backups_dir
        or campaign_db.resolve() != campaign_db
    ):
        raise CampaignArchiveError("unsafe_campaign_path")
    _require_independent_archive_file(campaign_db, error="unsafe_campaign_path")
    return campaign_db, backups_dir


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require_archive_space(directory: Path, minimum_bytes: int) -> None:
    if shutil.disk_usage(directory).free < minimum_bytes:
        raise CampaignArchiveError("insufficient_archive_space")


def _check_database(path: Path) -> _DatabaseCheck:
    if not path.is_file() or path.is_symlink():
        raise CampaignArchiveError("invalid_database")
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as connection:
            if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise CampaignArchiveError("invalid_database")
            if connection.execute("PRAGMA foreign_key_check").fetchall():
                raise CampaignArchiveError("invalid_database")
            rows = connection.execute(
                "SELECT name, sql FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            if not REQUIRED_TABLES.issubset({name for name, _ in rows}):
                raise CampaignArchiveError("invalid_database")
            detached_sql = dict(rows).get(_DETACHED_CREDENTIAL_TABLE)
            if detached_sql is not None and detached_sql.strip() != _DETACHED_CREDENTIAL_SQL:
                raise CampaignArchiveError("invalid_database")
            schema = json.dumps(rows, ensure_ascii=True, separators=(",", ":"))
            without_credentials = json.dumps(
                [(name, sql) for name, sql in rows if name not in {
                    "session_role_credentials", "scenario_workcopies", "local_ai_configuration",
                    "investigator_workcopies", "investigator_roll_keys", "keeper_review_workcopies",
                    "investigator_action_workcopies",
                    _DETACHED_CREDENTIAL_TABLE,
                }],
                ensure_ascii=True, separators=(",", ":"),
            )
            count = int(connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0])
            return _DatabaseCheck(
                schema_signature=hashlib.sha256(schema.encode("utf-8")).hexdigest(),
                session_count=count,
                schema_without_credentials=hashlib.sha256(without_credentials.encode("utf-8")).hexdigest(),
                credential_table_sql=next((sql for name, sql in rows if name == "session_role_credentials"), None),
                workcopy_table_sql=next((sql for name, sql in rows if name == "scenario_workcopies"), None),
                local_ai_table_sql=next((sql for name, sql in rows if name == "local_ai_configuration"), None),
                character_tables=tuple((name, sql) for name, sql in rows if name in {
                    "investigator_workcopies", "investigator_roll_keys",
                }),
                review_workcopy_table_sql=next((sql for name, sql in rows if name == 'keeper_review_workcopies'), None),
                action_workcopy_table_sql=next((sql for name, sql in rows if name == "investigator_action_workcopies"), None),
                detached_credential_table=detached_sql is not None,
            )
    except sqlite3.DatabaseError as exc:
        raise CampaignArchiveError("invalid_database") from exc


def _validate_saved_sessions(path: Path) -> None:
    from coc_runner.domain.errors import StoredSessionUnreadable
    from coc_runner.infrastructure.stored_session_payload import read_stored_session

    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
            connection.execute("PRAGMA query_only = ON")
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            for session_id, version, status, language, payload in connection.execute(
                "SELECT session_id, current_version, status, language_preference, session_json FROM sessions"
            ):
                read_stored_session(payload, session_id=session_id, state_version=version,
                                    header=(status, language))
            history_queries = ["SELECT session_id, version, session_json FROM session_snapshots"]
            if "session_checkpoints" in tables:
                history_queries.append("SELECT source_session_id, source_session_version, snapshot_json FROM session_checkpoints")
            for query in history_queries:
                for session_id, version, payload in connection.execute(query):
                    read_stored_session(payload, session_id=session_id, state_version=version)
    except (sqlite3.DatabaseError, StoredSessionUnreadable):
        raise CampaignArchiveError("invalid_session_payload") from None


def _archive_name(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}-{stamp}-{uuid4().hex[:12]}.sqlite"


def _write_manifest(path: Path, check: _DatabaseCheck | None) -> CampaignBackup:
    backup = CampaignBackup(
        path=path,
        sha256=_sha256(path),
        size_bytes=path.stat().st_size,
        session_count=check.session_count if check else 0,
    )
    manifest = {
        "format": ARCHIVE_FORMAT,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "file_name": path.name,
        "sha256": backup.sha256,
        "size_bytes": backup.size_bytes,
        "schema_signature": check.schema_signature if check else None,
        "session_count": backup.session_count,
        "valid_sqlite": check is not None,
    }
    manifest_path = path.with_suffix(".json")
    # Stage beside the final file for atomic replacement without doubling its name.
    temporary_manifest = manifest_path.with_name(f".meta-{uuid4().hex}.tmp")
    created = False
    try:
        with temporary_manifest.open("x", encoding="utf-8") as stream:
            created = True
            json.dump(manifest, stream, ensure_ascii=True, indent=2)
        os.replace(temporary_manifest, manifest_path)
    finally:
        if created:
            temporary_manifest.unlink(missing_ok=True)
    return backup


def create_campaign_backup(project_root: Path, *, automatic: bool = False) -> CampaignBackup:
    campaign_db, backups_dir = _campaign_paths(project_root)
    if not campaign_db.exists():
        raise CampaignArchiveError("no_campaign")
    source_check = _check_database(campaign_db)
    try:
        backups_dir.mkdir(parents=True, exist_ok=True)
        _require_archive_space(backups_dir, campaign_db.stat().st_size)
    except OSError as exc:
        raise CampaignArchiveError("backup_failed") from exc
    backup_path = backups_dir / _archive_name(_AUTOMATIC_PREFIX if automatic else "campaigns")
    temporary_path = backups_dir / f".{backup_path.name}.tmp"
    try:
        with closing(sqlite3.connect(f"{campaign_db.as_uri()}?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(temporary_path)) as destination:
                source.backup(destination)
        copied_check = _check_database(temporary_path)
        if copied_check != source_check:
            raise CampaignArchiveError("backup_changed_during_copy")
        _validate_saved_sessions(temporary_path)
        os.replace(temporary_path, backup_path)
        return _write_manifest(backup_path, copied_check)
    except (sqlite3.DatabaseError, OSError) as exc:
        raise CampaignArchiveError("backup_failed") from exc
    finally:
        temporary_path.unlink(missing_ok=True)
        if backup_path.exists() and not backup_path.with_suffix(".json").exists():
            backup_path.unlink()


def keep_daily_backup(project_root: Path) -> CampaignBackup | None:
    """Save a copy before the first game of the day. Never in the way: a failure only means no copy."""
    try:
        campaign_db, backups_dir = _campaign_paths(project_root)
        if not campaign_db.is_file():
            return None
        newest = max((path.stat().st_mtime for path in backups_dir.glob("campaigns-*.sqlite")), default=0.0)
        if campaign_db.stat().st_mtime <= newest or datetime.fromtimestamp(newest).date() == datetime.now().date():
            return None
        backup = create_campaign_backup(project_root, automatic=True)
        for old in sorted(backups_dir.glob(f"{_AUTOMATIC_PREFIX}-*.sqlite"), reverse=True)[AUTOMATIC_BACKUPS_KEPT:]:
            old.with_suffix(".json").unlink(missing_ok=True)
            old.unlink()
        return backup
    except (CampaignArchiveError, OSError):
        return None


def _verified_backup(project_root: Path, selected_path: Path) -> tuple[Path, _DatabaseCheck, str]:
    _, backups_dir = _campaign_paths(project_root)
    backup_path = selected_path.resolve()
    if (
        selected_path.is_symlink()
        or selected_path.parent.resolve() != backups_dir
        or backup_path.parent != backups_dir
        or backup_path.suffix != ".sqlite"
        or not backup_path.name.startswith("campaigns-")
    ):
        raise CampaignArchiveError("unsafe_backup_path")
    _require_independent_archive_file(backup_path, error="unsafe_backup_path")
    manifest_path = backup_path.with_suffix(".json")
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise CampaignArchiveError("invalid_manifest")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise CampaignArchiveError("invalid_manifest")
        actual_sha = _sha256(backup_path)
        if (
            manifest.get("format") != ARCHIVE_FORMAT
            or manifest.get("file_name") != backup_path.name
            or manifest.get("valid_sqlite") is not True
            or manifest.get("size_bytes") != backup_path.stat().st_size
            or manifest.get("sha256") != actual_sha
        ):
            raise CampaignArchiveError("backup_verification_failed")
        check = _check_database(backup_path)
        if (
            manifest.get("schema_signature") != check.schema_signature
            or manifest.get("session_count") != check.session_count
        ):
            raise CampaignArchiveError("backup_verification_failed")
        return backup_path, check, actual_sha
    except (OSError, json.JSONDecodeError) as exc:
        raise CampaignArchiveError("invalid_manifest") from exc


def list_campaign_backups(project_root: Path) -> list[CampaignBackup]:
    _, backups_dir = _campaign_paths(project_root)
    if not backups_dir.exists():
        return []
    backups: list[CampaignBackup] = []
    for path in sorted(backups_dir.glob("campaigns-*.sqlite"), reverse=True):
        try:
            verified_path, check, verified_sha = _verified_backup(project_root, path)
            _validate_saved_sessions(verified_path)
        except CampaignArchiveError:
            continue
        backups.append(
            CampaignBackup(
                path=verified_path,
                sha256=verified_sha,
                size_bytes=verified_path.stat().st_size,
                session_count=check.session_count,
            )
        )
    return backups


def _require_settled_campaign_db(campaign_db: Path) -> None:
    for suffix in ("-wal", "-shm", "-journal"):
        if Path(f"{campaign_db}{suffix}").exists():
            raise CampaignArchiveError("pending_sqlite_journal")


@contextmanager
def _exclusive_campaign_restore(campaign_db: Path) -> Iterator[None]:
    try:
        with campaign_database_use(campaign_db, exclusive=True):
            yield
    except CampaignDatabaseUseError as exc:
        raise CampaignArchiveError(str(exc)) from exc


def _inspect_restore_target(campaign_db: Path, backup_check: _DatabaseCheck) -> _RestoreTarget:
    _require_settled_campaign_db(campaign_db)
    current_check: _DatabaseCheck | None = None
    current_playable = False
    current_sha: str | None = None
    if campaign_db.exists():
        if campaign_db.is_symlink():
            raise CampaignArchiveError("unsafe_campaign_path")
        current_sha = _sha256(campaign_db)
        try:
            current_check = _check_database(campaign_db)
        except CampaignArchiveError:
            pass
        if current_check and not _restore_schemas_compatible(current_check, backup_check):
            raise CampaignArchiveError("incompatible_schema")
        if current_check:
            try:
                _validate_saved_sessions(campaign_db)
                current_playable = True
            except CampaignArchiveError:
                pass
    return _RestoreTarget(current_sha, current_check, current_playable)


def _require_matching_restore_target(campaign_db: Path, target: _RestoreTarget) -> None:
    _require_independent_archive_file(campaign_db, error="unsafe_campaign_path")
    _require_settled_campaign_db(campaign_db)
    sha = _sha256(campaign_db) if campaign_db.exists() else None
    if sha != target.sha256:
        raise CampaignArchiveError("campaign_changed_after_preview")


def restore_campaign_backup(project_root: Path, selected_path: Path) -> CampaignRestore:
    campaign_db, backups_dir = _campaign_paths(project_root)
    backup_path, backup_check, _ = _verified_backup(project_root, selected_path)
    target = _inspect_restore_target(campaign_db, backup_check)
    return _restore_verified_database(campaign_db, backups_dir, backup_path, backup_check, target)


def _restore_verified_database(
    campaign_db: Path, backups_dir: Path, backup_path: Path, backup_check: _DatabaseCheck, target: _RestoreTarget,
    *, expected_backup_sha256: str | None = None,
) -> CampaignRestore:
    with _exclusive_campaign_restore(campaign_db):
        return _replace_verified_database(
            campaign_db, backups_dir, backup_path, backup_check, target,
            expected_backup_sha256=expected_backup_sha256,
        )


def _replace_verified_database(
    campaign_db: Path, backups_dir: Path, backup_path: Path, backup_check: _DatabaseCheck, target: _RestoreTarget,
    *, expected_backup_sha256: str | None,
) -> CampaignRestore:
    stage_path = campaign_db.with_name(f".campaigns-restore-{uuid4().hex}.sqlite")
    previous_path: Path | None = None
    try:
        _require_matching_restore_target(campaign_db, target)
        current_size = campaign_db.stat().st_size if campaign_db.exists() else 0
        _require_archive_space(campaign_db.parent, backup_path.stat().st_size + current_size)
        with closing(sqlite3.connect(f"{backup_path.as_uri()}?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(stage_path)) as destination:
                source.backup(destination)
        if expected_backup_sha256 is not None and _sha256(backup_path) != expected_backup_sha256:
            raise CampaignArchiveError("backup_changed_after_preview")
        if _check_database(stage_path) != backup_check:
            raise CampaignArchiveError("backup_changed_during_copy")
        _validate_saved_sessions(stage_path)
        if target.check:
            _preserve_current_role_revocations(campaign_db, stage_path, target.check, backup_check)
        restored_check = _check_database(stage_path)
        _require_matching_restore_target(campaign_db, target)
        if campaign_db.exists():
            backups_dir.mkdir(parents=True, exist_ok=True)
            previous_path = backups_dir / _archive_name(
                "campaigns" if target.playable else "quarantine"
            )
            shutil.copyfile(campaign_db, previous_path)
            if target.sha256 != _sha256(previous_path):
                raise CampaignArchiveError("campaign_changed_during_copy")
            _write_manifest(previous_path, target.check if target.playable else None)
            _require_matching_restore_target(campaign_db, target)
        os.replace(stage_path, campaign_db)
        if _check_database(campaign_db) != restored_check:
            raise CampaignArchiveError("restored_database_invalid")
        return CampaignRestore(campaign_db, previous_path, backup_check.session_count)
    except (sqlite3.DatabaseError, OSError) as exc:
        raise CampaignArchiveError("restore_failed") from exc
    finally:
        stage_path.unlink(missing_ok=True)


def _recent_scenario_titles(path: Path) -> tuple[str, ...]:
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
        titles = db.execute(
            "SELECT json_extract(session_json, '$.scenario.title') FROM sessions "
            "ORDER BY json_extract(session_json, '$.updated_at') DESC, session_id DESC LIMIT 3"
        ).fetchall()
    return tuple(" ".join(value.split())[:50] for (value,) in titles if isinstance(value, str) and value.strip())


@contextmanager
def prepare_campaign_restore(project_root: Path, selected_path: Path) -> Iterator[CampaignRestorePreview]:
    """Preview a validated backup and bind its confirmation to the observed bytes."""
    campaign_db, backups_dir = _campaign_paths(project_root)
    with _exclusive_campaign_restore(campaign_db):
        _require_settled_campaign_db(campaign_db)
    portable = selected_path.suffix.lower() == ".cocsave"
    with ExitStack() as cleanup:
        try:
            if selected_path.is_symlink() or not selected_path.is_file():
                raise CampaignArchiveError("invalid_bundle" if portable else "unsafe_backup_path")
            if portable:
                if selected_path.stat().st_size > MAX_BUNDLE_CONTAINER_BYTES:
                    raise CampaignArchiveError("bundle_too_large")
                source_path = selected_path.resolve()
                source_sha = _sha256(source_path)
                campaign_db.parent.mkdir(parents=True, exist_ok=True)
                temp_dir = cleanup.enter_context(TemporaryDirectory(prefix=".restore-preview-", dir=campaign_db.parent))
                backup_path = Path(temp_dir) / "verified.sqlite"
                backup_check = _validated_bundle_database(source_path, backup_path)
            else:
                backup_path, backup_check, source_sha = _verified_backup(project_root, selected_path)
                source_path = backup_path
                _validate_saved_sessions(backup_path)
            backup_sha = _sha256(backup_path) if portable else source_sha
            titles = _recent_scenario_titles(backup_path)
            if _sha256(source_path) != source_sha:
                raise CampaignArchiveError("backup_changed_after_preview")
            with _exclusive_campaign_restore(campaign_db):
                target = _inspect_restore_target(campaign_db, backup_check)
                _require_matching_restore_target(campaign_db, target)
        except (OSError, sqlite3.DatabaseError) as exc:
            raise CampaignArchiveError("restore_failed") from exc

        active = True

        def restore() -> CampaignRestore:
            nonlocal active
            if not active:
                raise CampaignArchiveError("restore_preview_expired")
            active = False
            if _campaign_paths(project_root) != (campaign_db, backups_dir):
                raise CampaignArchiveError("unsafe_campaign_path")
            try:
                if (selected_path.is_symlink() or selected_path.resolve() != source_path
                        or _sha256(source_path) != source_sha or _sha256(backup_path) != backup_sha):
                    raise CampaignArchiveError("backup_changed_after_preview")
            except OSError as exc:
                raise CampaignArchiveError("backup_changed_after_preview") from exc
            return _restore_verified_database(
                campaign_db, backups_dir, backup_path, backup_check, target, expected_backup_sha256=backup_sha,
            )

        try:
            yield CampaignRestorePreview(
                source_name=selected_path.name, session_count=backup_check.session_count,
                recent_scenario_titles=titles, current_exists=target.sha256 is not None,
                current_session_count=target.check.session_count if target.check and target.playable else None,
                restore=restore,
            )
        finally:
            active = False


def _credential_table_sql() -> str:
    from sqlalchemy.dialects.sqlite import dialect
    from sqlalchemy.schema import CreateTable
    from coc_runner.infrastructure.models import SessionRoleCredentialRecord

    return str(CreateTable(SessionRoleCredentialRecord.__table__).compile(dialect=dialect())).strip()


def _restore_schemas_compatible(current: _DatabaseCheck, backup: _DatabaseCheck) -> bool:
    if current.schema_signature == backup.schema_signature:
        return True
    if current.schema_without_credentials != backup.schema_without_credentials:
        return False
    from sqlalchemy.dialects.sqlite import dialect
    from sqlalchemy.schema import CreateTable
    from coc_runner.infrastructure.models import (
        ScenarioWorkCopyRecord, LocalAIConfigurationRecord,
        InvestigatorWorkCopyRecord, InvestigatorRollKeyRecord, KeeperReviewWorkCopyRecord,
        InvestigatorActionWorkCopyRecord,
    )

    workcopy_sql = str(CreateTable(ScenarioWorkCopyRecord.__table__).compile(dialect=dialect())).strip()
    local_ai_sql = str(CreateTable(LocalAIConfigurationRecord.__table__).compile(dialect=dialect())).strip()
    review_workcopy_sql = str(CreateTable(KeeperReviewWorkCopyRecord.__table__).compile(dialect=dialect())).strip()
    action_workcopy_sql = str(CreateTable(InvestigatorActionWorkCopyRecord.__table__).compile(dialect=dialect())).strip()
    character_sql = {record.__tablename__: str(CreateTable(record.__table__).compile(dialect=dialect())).strip()
                     for record in (InvestigatorWorkCopyRecord, InvestigatorRollKeyRecord)}
    if any(sql.strip() != character_sql[name] for check in (current, backup) for name, sql in check.character_tables):
        return False
    return all(sql is None or sql.strip() == expected for sql, expected in (
        (current.credential_table_sql, _credential_table_sql()),
        (backup.credential_table_sql, _credential_table_sql()),
        (current.workcopy_table_sql, workcopy_sql),
        (backup.workcopy_table_sql, workcopy_sql),
        (current.local_ai_table_sql, local_ai_sql),
        (backup.local_ai_table_sql, local_ai_sql),
        (current.review_workcopy_table_sql, review_workcopy_sql),
        (backup.review_workcopy_table_sql, review_workcopy_sql),
        (current.action_workcopy_table_sql, action_workcopy_sql),
        (backup.action_workcopy_table_sql, action_workcopy_sql),
    ))


def _preserve_current_role_revocations(
    current_path: Path, stage_path: Path, current: _DatabaseCheck, backup: _DatabaseCheck,
) -> None:
    if current.credential_table_sql is None and not current.detached_credential_table:
        return
    if current.credential_table_sql is not None and current.credential_table_sql.strip() != _credential_table_sql():
        raise CampaignArchiveError("incompatible_schema")
    with (
        closing(sqlite3.connect(f"{current_path.as_uri()}?mode=ro", uri=True)) as source,
        closing(sqlite3.connect(stage_path)) as stage,
        stage,
    ):
        # Restore metadata for cases absent from this save is not live authorization.
        detached = source.execute(
            f"SELECT session_id, access_fingerprint, role, secret_hex, updated_at FROM {_DETACHED_CREDENTIAL_TABLE}"
        ) if current.detached_credential_table else ()
        active = source.execute(
            "SELECT r.session_id, a.secret_hex, r.role, r.secret_hex, r.updated_at "
            "FROM session_role_credentials r JOIN session_role_access a ON a.session_id=r.session_id"
        ) if current.credential_table_sql else ()
        have_detached = backup.detached_credential_table
        have_active = backup.credential_table_sql is not None
        for sid, fingerprint, role, secret, updated in chain(
            detached,
            ((sid, _access_fingerprint(parent), role, secret, updated)
             for sid, parent, role, secret, updated in active),
        ):
            parent = stage.execute(
                "SELECT a.secret_hex FROM session_role_access a JOIN sessions s ON s.session_id=a.session_id "
                "WHERE a.session_id=?", (sid,),
            ).fetchone()
            if parent is not None and _access_fingerprint(parent[0]) == fingerprint:
                if not have_active:
                    stage.execute(_credential_table_sql())
                    have_active = True
                stage.execute(
                    "INSERT INTO session_role_credentials (session_id, role, secret_hex, updated_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(session_id,role) DO UPDATE SET secret_hex=excluded.secret_hex, updated_at=excluded.updated_at",
                    (sid, role, secret, updated),
                )
                if have_detached:
                    stage.execute(
                        f"DELETE FROM {_DETACHED_CREDENTIAL_TABLE} WHERE session_id=? AND access_fingerprint=? AND role=?",
                        (sid, fingerprint, role),
                    )
            else:
                if not have_detached:
                    stage.execute(_DETACHED_CREDENTIAL_SQL)
                    have_detached = True
                stage.execute(
                    f"INSERT INTO {_DETACHED_CREDENTIAL_TABLE} "
                    "(session_id, access_fingerprint, role, secret_hex, updated_at) VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(session_id,access_fingerprint,role) "
                    "DO UPDATE SET secret_hex=excluded.secret_hex, updated_at=excluded.updated_at",
                    (sid, fingerprint, role, secret, updated),
                )


def _access_fingerprint(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def export_campaign_bundle(project_root: Path, destination: Path) -> Path:
    if destination.suffix.lower() != ".cocsave" or destination.is_symlink():
        raise CampaignArchiveError("invalid_export_path")
    if destination.exists():
        raise CampaignArchiveError("export_path_exists")
    campaign_db, _ = _campaign_paths(project_root)
    try:
        if campaign_db.stat().st_size > MAX_EXPANDED_BUNDLE_DATABASE_BYTES:
            raise CampaignArchiveError("bundle_too_large")
    except FileNotFoundError:
        raise CampaignArchiveError("no_campaign") from None
    except OSError as exc:
        raise CampaignArchiveError("export_failed") from exc
    backup = create_campaign_backup(project_root)
    if backup.size_bytes > MAX_EXPANDED_BUNDLE_DATABASE_BYTES:
        raise CampaignArchiveError("bundle_too_large")
    compact = backup.size_bytes > MAX_BUNDLE_DATABASE_BYTES
    created = False
    completed = False
    try:
        with zipfile.ZipFile(destination, mode="x", compression=zipfile.ZIP_STORED) as bundle:
            created = True
            if compact:
                bundle.write(backup.path, arcname="campaigns.sqlite", compress_type=zipfile.ZIP_DEFLATED, compresslevel=3)
                if bundle.getinfo("campaigns.sqlite").compress_size > MAX_BUNDLE_DATABASE_BYTES:
                    raise CampaignArchiveError("bundle_too_large")
                manifest = json.loads(backup.path.with_suffix(".json").read_text(encoding="utf-8"))
                manifest["bundle_format"] = COMPACT_BUNDLE_FORMAT
                bundle.writestr("manifest.json", json.dumps(manifest, ensure_ascii=True))
            else:
                bundle.write(backup.path, arcname="campaigns.sqlite")
                bundle.write(backup.path.with_suffix(".json"), arcname="manifest.json")
        completed = True
        return destination
    except FileExistsError as exc:
        raise CampaignArchiveError("export_path_exists") from exc
    except (OSError, zipfile.BadZipFile) as exc:
        raise CampaignArchiveError("export_failed") from exc
    finally:
        if created and not completed:
            destination.unlink(missing_ok=True)


def _bundle_members(bundle: zipfile.ZipFile) -> tuple[zipfile.ZipInfo, zipfile.ZipInfo]:
    infos = bundle.infolist()
    if (
        len(infos) != 2
        or {info.filename for info in infos} != {"campaigns.sqlite", "manifest.json"}
        or any(info.is_dir() or info.flag_bits & 1 for info in infos)
    ):
        raise CampaignArchiveError("invalid_bundle")
    database, manifest = bundle.getinfo("campaigns.sqlite"), bundle.getinfo("manifest.json")
    if (
        manifest.compress_type != zipfile.ZIP_STORED
        or manifest.compress_size != manifest.file_size
        or database.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
        or (database.compress_type == zipfile.ZIP_STORED and database.compress_size != database.file_size)
    ):
        raise CampaignArchiveError("invalid_bundle")
    expanded_limit = (
        MAX_EXPANDED_BUNDLE_DATABASE_BYTES if database.compress_type == zipfile.ZIP_DEFLATED else MAX_BUNDLE_DATABASE_BYTES
    )
    if (
        database.file_size > expanded_limit
        or database.compress_size > MAX_BUNDLE_DATABASE_BYTES
        or manifest.file_size > MAX_BUNDLE_MANIFEST_BYTES
    ):
        raise CampaignArchiveError("bundle_too_large")
    return database, manifest


def _read_bundle_manifest(
    bundle: zipfile.ZipFile, database: zipfile.ZipInfo, member: zipfile.ZipInfo,
) -> dict[str, object]:
    try:
        manifest = json.loads(bundle.read(member).decode("utf-8"))
    except (ValueError, RecursionError):
        raise CampaignArchiveError("invalid_bundle") from None
    if not isinstance(manifest, dict):
        raise CampaignArchiveError("invalid_bundle")
    if database.compress_type == zipfile.ZIP_DEFLATED:
        if manifest.get("bundle_format") != COMPACT_BUNDLE_FORMAT:
            raise CampaignArchiveError("invalid_bundle")
    elif "bundle_format" in manifest:
        raise CampaignArchiveError("invalid_bundle")
    if (
        manifest.get("format") != ARCHIVE_FORMAT
        or manifest.get("valid_sqlite") is not True
        or type(manifest.get("size_bytes")) is not int
        or manifest["size_bytes"] != database.file_size
    ):
        raise CampaignArchiveError("backup_verification_failed")
    return manifest


def _copy_verified_bundle_db(
    bundle: zipfile.ZipFile, member: zipfile.ZipInfo, path: Path, expected_sha: object,
) -> None:
    digest = hashlib.sha256()
    remaining = member.file_size
    with bundle.open(member) as source, path.open("xb") as destination:
        while remaining:
            data = source.read(min(remaining, BUNDLE_BLOCK_BYTES))
            if not data or len(data) > remaining:
                raise CampaignArchiveError("backup_verification_failed")
            digest.update(data)
            destination.write(data)
            remaining -= len(data)
        if source.read(1) or not isinstance(expected_sha, str) or digest.hexdigest() != expected_sha:
            raise CampaignArchiveError("backup_verification_failed")


def _read_bundle_db(stream: BinaryIO, path: Path) -> dict[str, object]:
    size = os.fstat(stream.fileno()).st_size
    if size > MAX_BUNDLE_CONTAINER_BYTES:
        raise CampaignArchiveError("bundle_too_large")
    # Our two-member bundles have no archive comment or spanning. Bound the ZIP
    # directory before zipfile reads it all into memory, independently of payload size.
    tail = size - _ZIP_DIRECTORY_TRAILER.size
    if tail < 0:
        raise CampaignArchiveError("invalid_bundle")
    stream.seek(tail)
    trailer = stream.read(_ZIP_DIRECTORY_TRAILER.size)
    if len(trailer) != _ZIP_DIRECTORY_TRAILER.size:
        raise CampaignArchiveError("invalid_bundle")
    signature, disk, start_disk, disk_entries, entries, directory_size, directory_offset, comment = (
        _ZIP_DIRECTORY_TRAILER.unpack(trailer)
    )
    if (
        signature != b"PK\x05\x06"
        or disk or start_disk or comment or disk_entries != 2 or entries != 2
        or directory_size > MAX_BUNDLE_DIRECTORY_BYTES
        or directory_size + directory_offset != tail
    ):
        raise CampaignArchiveError("invalid_bundle")
    if tail >= 20:
        stream.seek(tail - 20)
        if stream.read(4) == b"PK\x06\x07":
            raise CampaignArchiveError("invalid_bundle")
    with zipfile.ZipFile(stream, mode="r") as bundle:
        database, manifest_entry = _bundle_members(bundle)
        manifest = _read_bundle_manifest(bundle, database, manifest_entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        _require_archive_space(path.parent, database.file_size)
        _copy_verified_bundle_db(bundle, database, path, manifest.get("sha256"))
    return manifest


def _validated_bundle_database(bundle_path: Path, temporary_path: Path) -> _DatabaseCheck:
    try:
        with bundle_path.open("rb") as stream:
            manifest = _read_bundle_db(stream, temporary_path)
        check = _check_database(temporary_path)
        if (
            manifest.get("schema_signature") != check.schema_signature
            or manifest.get("session_count") != check.session_count
        ):
            raise CampaignArchiveError("backup_verification_failed")
        _validate_saved_sessions(temporary_path)
        return check
    except (zipfile.BadZipFile, zlib.error, EOFError, UnicodeError, NotImplementedError) as exc:
        raise CampaignArchiveError("invalid_bundle") from exc


def import_campaign_bundle(project_root: Path, bundle_path: Path) -> CampaignBackup:
    if bundle_path.suffix.lower() != ".cocsave" or not bundle_path.is_file() or bundle_path.is_symlink():
        raise CampaignArchiveError("invalid_bundle")
    _, backups_dir = _campaign_paths(project_root)
    imported_path = backups_dir / _archive_name("campaigns")
    temporary_path = backups_dir / f".{imported_path.name}.tmp"
    try:
        check = _validated_bundle_database(bundle_path, temporary_path)
        os.replace(temporary_path, imported_path)
        return _write_manifest(imported_path, check)
    except OSError as exc:
        raise CampaignArchiveError("import_failed") from exc
    finally:
        temporary_path.unlink(missing_ok=True)
        if imported_path.exists() and not imported_path.with_suffix(".json").exists():
            imported_path.unlink()
