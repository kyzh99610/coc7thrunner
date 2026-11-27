from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import zipfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from coc_runner.infrastructure.database import require_independent_sqlite_file


ARCHIVE_FORMAT = "coc7thrunner-local-campaign-v1"
REQUIRED_TABLES = frozenset({"sessions", "session_snapshots", "session_role_access"})
MAX_BUNDLE_DATABASE_BYTES = 512 * 1024 * 1024
MAX_BUNDLE_MANIFEST_BYTES = 16 * 1024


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
class _DatabaseCheck:
    schema_signature: str
    session_count: int
    schema_without_credentials: str
    credential_table_sql: str | None
    workcopy_table_sql: str | None
    local_ai_table_sql: str | None = None
    character_tables: tuple[tuple[str, str], ...] = ()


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
            schema = json.dumps(rows, ensure_ascii=True, separators=(",", ":"))
            without_credentials = json.dumps(
                [(name, sql) for name, sql in rows if name not in {
                    "session_role_credentials", "scenario_workcopies", "local_ai_configuration",
                    "investigator_workcopies", "investigator_roll_keys",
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
            )
    except sqlite3.DatabaseError as exc:
        raise CampaignArchiveError("invalid_database") from exc


def _validate_saved_sessions(path: Path) -> None:
    from pydantic import ValidationError
    from coc_runner.domain.models import SessionState

    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
            connection.execute("PRAGMA query_only = ON")
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            for session_id, version, status, language, payload in connection.execute(
                "SELECT session_id, current_version, status, language_preference, session_json FROM sessions"
            ):
                saved = SessionState.model_validate_json(payload)
                if (saved.session_id, saved.state_version, saved.status.value, saved.language_preference.value) != (
                    session_id, version, status, language,
                ):
                    raise CampaignArchiveError("invalid_session_payload")
            history_queries = ["SELECT session_id, version, session_json FROM session_snapshots"]
            if "session_checkpoints" in tables:
                history_queries.append("SELECT source_session_id, source_session_version, snapshot_json FROM session_checkpoints")
            for query in history_queries:
                for session_id, version, payload in connection.execute(query):
                    saved = SessionState.model_validate_json(payload)
                    if (saved.session_id, saved.state_version) != (session_id, version):
                        raise CampaignArchiveError("invalid_session_payload")
    except (sqlite3.DatabaseError, ValidationError):
        # Validation errors may include the original private payload.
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
    temporary_manifest = manifest_path.with_name(
        f".{manifest_path.name}.{uuid4().hex}.tmp"
    )
    try:
        with temporary_manifest.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, ensure_ascii=True, indent=2)
        os.replace(temporary_manifest, manifest_path)
    finally:
        temporary_manifest.unlink(missing_ok=True)
    return backup


def create_campaign_backup(project_root: Path) -> CampaignBackup:
    campaign_db, backups_dir = _campaign_paths(project_root)
    if not campaign_db.exists():
        raise CampaignArchiveError("no_campaign")
    source_check = _check_database(campaign_db)
    try:
        backups_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CampaignArchiveError("backup_failed") from exc
    backup_path = backups_dir / _archive_name("campaigns")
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


def _verified_backup(project_root: Path, selected_path: Path) -> tuple[Path, _DatabaseCheck]:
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
        if (
            manifest.get("format") != ARCHIVE_FORMAT
            or manifest.get("file_name") != backup_path.name
            or manifest.get("valid_sqlite") is not True
            or manifest.get("size_bytes") != backup_path.stat().st_size
            or manifest.get("sha256") != _sha256(backup_path)
        ):
            raise CampaignArchiveError("backup_verification_failed")
        check = _check_database(backup_path)
        if (
            manifest.get("schema_signature") != check.schema_signature
            or manifest.get("session_count") != check.session_count
        ):
            raise CampaignArchiveError("backup_verification_failed")
        return backup_path, check
    except (OSError, json.JSONDecodeError) as exc:
        raise CampaignArchiveError("invalid_manifest") from exc


def list_campaign_backups(project_root: Path) -> list[CampaignBackup]:
    _, backups_dir = _campaign_paths(project_root)
    if not backups_dir.exists():
        return []
    backups: list[CampaignBackup] = []
    for path in sorted(backups_dir.glob("campaigns-*.sqlite"), reverse=True):
        try:
            verified_path, check = _verified_backup(project_root, path)
            _validate_saved_sessions(verified_path)
        except CampaignArchiveError:
            continue
        backups.append(
            CampaignBackup(
                path=verified_path,
                sha256=_sha256(verified_path),
                size_bytes=verified_path.stat().st_size,
                session_count=check.session_count,
            )
        )
    return backups


def restore_campaign_backup(project_root: Path, selected_path: Path) -> CampaignRestore:
    campaign_db, backups_dir = _campaign_paths(project_root)
    backup_path, backup_check = _verified_backup(project_root, selected_path)
    for suffix in ("-wal", "-shm", "-journal"):
        if Path(f"{campaign_db}{suffix}").exists():
            raise CampaignArchiveError("pending_sqlite_journal")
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
    stage_path = campaign_db.with_name(f".campaigns-restore-{uuid4().hex}.sqlite")
    previous_path: Path | None = None
    try:
        with closing(sqlite3.connect(f"{backup_path.as_uri()}?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(stage_path)) as destination:
                source.backup(destination)
        if _check_database(stage_path) != backup_check:
            raise CampaignArchiveError("backup_changed_during_copy")
        _validate_saved_sessions(stage_path)
        if current_check:
            _preserve_current_role_revocations(campaign_db, stage_path, current_check, backup_check)
        restored_check = _check_database(stage_path)
        if campaign_db.exists():
            previous_path = backups_dir / _archive_name(
                "campaigns" if current_playable else "quarantine"
            )
            before_sha = current_sha
            shutil.copyfile(campaign_db, previous_path)
            if before_sha != _sha256(campaign_db) or before_sha != _sha256(previous_path):
                raise CampaignArchiveError("campaign_changed_during_copy")
            _write_manifest(previous_path, current_check if current_playable else None)
        os.replace(stage_path, campaign_db)
        if _check_database(campaign_db) != restored_check:
            raise CampaignArchiveError("restored_database_invalid")
        return CampaignRestore(campaign_db, previous_path, backup_check.session_count)
    except (sqlite3.DatabaseError, OSError) as exc:
        raise CampaignArchiveError("restore_failed") from exc
    finally:
        stage_path.unlink(missing_ok=True)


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
        InvestigatorWorkCopyRecord, InvestigatorRollKeyRecord,
    )

    workcopy_sql = str(CreateTable(ScenarioWorkCopyRecord.__table__).compile(dialect=dialect())).strip()
    local_ai_sql = str(CreateTable(LocalAIConfigurationRecord.__table__).compile(dialect=dialect())).strip()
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
    ))


def _preserve_current_role_revocations(
    current_path: Path, stage_path: Path, current: _DatabaseCheck, backup: _DatabaseCheck,
) -> None:
    if current.credential_table_sql is None:
        return
    if current.credential_table_sql.strip() != _credential_table_sql():
        raise CampaignArchiveError("incompatible_schema")
    with closing(sqlite3.connect(f"{current_path.as_uri()}?mode=ro", uri=True)) as source:
        credentials = source.execute(
            "SELECT r.session_id, r.role, r.secret_hex, r.updated_at, a.secret_hex "
            "FROM session_role_credentials r JOIN session_role_access a ON a.session_id=r.session_id"
        ).fetchall()
    with closing(sqlite3.connect(stage_path)) as stage, stage:
        if backup.credential_table_sql is None:
            stage.execute(_credential_table_sql())
        # Restoring gameplay must not resurrect credentials already revoked on this device.
        for sid, role, secret, updated, parent_secret in credentials:
            if stage.execute("SELECT secret_hex FROM session_role_access WHERE session_id=?", (sid,)).fetchone() != (parent_secret,):
                continue
            stage.execute(
                "INSERT INTO session_role_credentials (session_id, role, secret_hex, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(session_id,role) DO UPDATE SET secret_hex=excluded.secret_hex, updated_at=excluded.updated_at",
                (sid, role, secret, updated),
            )


def export_campaign_bundle(project_root: Path, destination: Path) -> Path:
    if destination.suffix.lower() != ".cocsave" or destination.is_symlink():
        raise CampaignArchiveError("invalid_export_path")
    if destination.exists():
        raise CampaignArchiveError("export_path_exists")
    backup = create_campaign_backup(project_root)
    if backup.size_bytes > MAX_BUNDLE_DATABASE_BYTES:
        raise CampaignArchiveError("bundle_too_large")
    created = False
    completed = False
    try:
        with zipfile.ZipFile(destination, mode="x", compression=zipfile.ZIP_STORED) as bundle:
            created = True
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


def import_campaign_bundle(project_root: Path, bundle_path: Path) -> CampaignBackup:
    if (
        bundle_path.suffix.lower() != ".cocsave"
        or not bundle_path.is_file()
        or bundle_path.is_symlink()
    ):
        raise CampaignArchiveError("invalid_bundle")
    _, backups_dir = _campaign_paths(project_root)
    try:
        backups_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CampaignArchiveError("import_failed") from exc
    imported_path = backups_dir / _archive_name("campaigns")
    temporary_path = backups_dir / f".{imported_path.name}.tmp"
    try:
        with zipfile.ZipFile(bundle_path, mode="r") as bundle:
            infos = bundle.infolist()
            if (
                len(infos) != 2
                or {info.filename for info in infos}
                != {"campaigns.sqlite", "manifest.json"}
                or any(
                    info.is_dir()
                    or info.flag_bits & 1
                    or info.compress_type != zipfile.ZIP_STORED
                    for info in infos
                )
            ):
                raise CampaignArchiveError("invalid_bundle")
            database_info = bundle.getinfo("campaigns.sqlite")
            manifest_info = bundle.getinfo("manifest.json")
            if (
                database_info.file_size > MAX_BUNDLE_DATABASE_BYTES
                or manifest_info.file_size > MAX_BUNDLE_MANIFEST_BYTES
            ):
                raise CampaignArchiveError("bundle_too_large")
            manifest = json.loads(bundle.read("manifest.json").decode("utf-8"))
            if not isinstance(manifest, dict):
                raise CampaignArchiveError("invalid_bundle")
            with bundle.open("campaigns.sqlite") as source:
                with temporary_path.open("xb") as destination:
                    shutil.copyfileobj(source, destination, length=1024 * 1024)
        check = _check_database(temporary_path)
        if (
            manifest.get("format") != ARCHIVE_FORMAT
            or manifest.get("valid_sqlite") is not True
            or manifest.get("size_bytes") != temporary_path.stat().st_size
            or manifest.get("sha256") != _sha256(temporary_path)
            or manifest.get("schema_signature") != check.schema_signature
            or manifest.get("session_count") != check.session_count
        ):
            raise CampaignArchiveError("backup_verification_failed")
        _validate_saved_sessions(temporary_path)
        os.replace(temporary_path, imported_path)
        return _write_manifest(imported_path, check)
    except (OSError, zipfile.BadZipFile, UnicodeError, json.JSONDecodeError) as exc:
        raise CampaignArchiveError("invalid_bundle") from exc
    finally:
        temporary_path.unlink(missing_ok=True)
        if imported_path.exists() and not imported_path.with_suffix(".json").exists():
            imported_path.unlink()
