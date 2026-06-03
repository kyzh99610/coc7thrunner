from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from coc_runner.application.ai_sandbox_run_persistence import (
    SandboxRunRecord,
    SandboxRunRecordSummary,
    validate_sandbox_run_record,
)


DEFAULT_SANDBOX_RUN_INDEX_DB_PATH = Path(
    "build-artifacts/local-model-baseline/phase48a/ai-sandbox-run-index.sqlite"
)


@dataclass(frozen=True)
class PersistResult:
    db_path: str
    record_inserted: bool
    existing_record: bool
    run_fingerprint: str
    row_id: int
    db_written: bool
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False


def persist_sandbox_run_record(
    db_path: str | Path,
    record: SandboxRunRecord,
) -> PersistResult:
    validate_sandbox_run_record(record)
    path = validate_dev_sandbox_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        _ensure_schema(connection)
        existing_id = _existing_row_id(connection, record.run_fingerprint)
        if existing_id is not None:
            return PersistResult(
                db_path=str(path),
                record_inserted=False,
                existing_record=True,
                run_fingerprint=record.run_fingerprint,
                row_id=existing_id,
                db_written=True,
            )
        cursor = connection.execute(
            """
            INSERT INTO ai_sandbox_run_index (
                run_fingerprint,
                created_at_utc,
                display_locale,
                provider_preset,
                provider_model,
                provider_model_source,
                real_provider_success,
                real_provider_smoke_status,
                stop_reason,
                scenario_generated,
                party_generated,
                loop_ran,
                max_rounds_reached,
                provider_called,
                generation_provider_call_count,
                run_provider_call_count,
                total_provider_call_count,
                retry_count,
                raw_provider_body_persisted,
                db_written,
                review_enqueued,
                canonical_state_mutated,
                table_loop_used,
                behavior_memory_updated,
                artifact_run_json_path,
                artifact_preview_md_path,
                artifact_report_html_path,
                artifact_replay_viewer_path,
                sanitized_summary_json
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            _record_values(record),
        )
        row_id = int(cursor.lastrowid)
    return PersistResult(
        db_path=str(path),
        record_inserted=True,
        existing_record=False,
        run_fingerprint=record.run_fingerprint,
        row_id=row_id,
        db_written=True,
    )


def list_sandbox_run_records(
    db_path: str | Path,
    *,
    limit: int = 20,
) -> list[SandboxRunRecordSummary]:
    path = validate_dev_sandbox_db_path(db_path)
    if limit < 1 or limit > 200:
        raise ValueError("limit must be between 1 and 200")
    if not path.exists():
        return []
    with sqlite3.connect(path) as connection:
        _ensure_schema(connection)
        rows = connection.execute(
            """
            SELECT
                id,
                run_fingerprint,
                created_at_utc,
                display_locale,
                provider_preset,
                provider_model,
                real_provider_success,
                stop_reason,
                max_rounds_reached,
                total_provider_call_count
            FROM ai_sandbox_run_index
            ORDER BY id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
    return [
        SandboxRunRecordSummary(
            id=int(row[0]),
            run_fingerprint=str(row[1]),
            created_at_utc=str(row[2]),
            display_locale=str(row[3]),
            provider_preset=str(row[4] or ""),
            provider_model=str(row[5] or ""),
            real_provider_success=bool(row[6]),
            stop_reason=str(row[7] or ""),
            max_rounds_reached=bool(row[8]),
            total_provider_call_count=int(row[9] or 0),
        )
        for row in rows
    ]


def list_sandbox_run_record_payloads_read_only(
    db_path: str | Path,
    *,
    limit: int = 20,
) -> list[dict[str, object]]:
    path = validate_dev_sandbox_db_path(db_path)
    if limit < 1 or limit > 200:
        raise ValueError("limit must be between 1 and 200")
    if not path.exists():
        return []
    with sqlite3.connect(_read_only_uri(path), uri=True) as connection:
        if not _table_exists(connection, "ai_sandbox_run_index"):
            return []
        rows = connection.execute(
            """
            SELECT
                id,
                run_fingerprint,
                created_at_utc,
                display_locale,
                provider_preset,
                provider_model,
                provider_model_source,
                real_provider_success,
                real_provider_smoke_status,
                stop_reason,
                scenario_generated,
                party_generated,
                loop_ran,
                max_rounds_reached,
                provider_called,
                generation_provider_call_count,
                run_provider_call_count,
                total_provider_call_count,
                retry_count,
                raw_provider_body_persisted,
                db_written,
                review_enqueued,
                canonical_state_mutated,
                table_loop_used,
                behavior_memory_updated,
                artifact_run_json_path,
                artifact_preview_md_path,
                artifact_report_html_path,
                artifact_replay_viewer_path,
                sanitized_summary_json
            FROM ai_sandbox_run_index
            ORDER BY id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
    return [_row_payload(row) for row in rows]


def validate_dev_sandbox_db_path(db_path: str | Path) -> Path:
    path = Path(db_path)
    normalized = str(path).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized:
        raise ValueError("production DB path is forbidden for sandbox run index")
    if ".." in path.parts:
        raise ValueError("DB path traversal is forbidden")
    return path


def _ensure_schema(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_sandbox_run_index (
            id INTEGER PRIMARY KEY,
            run_fingerprint TEXT UNIQUE NOT NULL,
            created_at_utc TEXT NOT NULL,
            display_locale TEXT NOT NULL,
            provider_preset TEXT,
            provider_model TEXT,
            provider_model_source TEXT,
            real_provider_success INTEGER NOT NULL,
            real_provider_smoke_status TEXT,
            stop_reason TEXT,
            scenario_generated INTEGER NOT NULL,
            party_generated INTEGER NOT NULL,
            loop_ran INTEGER NOT NULL,
            max_rounds_reached INTEGER NOT NULL,
            provider_called INTEGER NOT NULL,
            generation_provider_call_count INTEGER,
            run_provider_call_count INTEGER,
            total_provider_call_count INTEGER,
            retry_count INTEGER NOT NULL,
            raw_provider_body_persisted INTEGER NOT NULL,
            db_written INTEGER NOT NULL,
            review_enqueued INTEGER NOT NULL,
            canonical_state_mutated INTEGER NOT NULL,
            table_loop_used INTEGER NOT NULL,
            behavior_memory_updated INTEGER NOT NULL,
            artifact_run_json_path TEXT,
            artifact_preview_md_path TEXT,
            artifact_report_html_path TEXT,
            artifact_replay_viewer_path TEXT,
            sanitized_summary_json TEXT NOT NULL
        )
        """
    )


def _table_exists(connection: sqlite3.Connection, table_name: str) -> bool:
    row = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def _existing_row_id(
    connection: sqlite3.Connection,
    run_fingerprint: str,
) -> int | None:
    row = connection.execute(
        "SELECT id FROM ai_sandbox_run_index WHERE run_fingerprint = ?",
        (run_fingerprint,),
    ).fetchone()
    return int(row[0]) if row else None


def _record_values(record: SandboxRunRecord) -> Sequence[object]:
    return (
        record.run_fingerprint,
        record.created_at_utc,
        record.display_locale,
        record.provider_preset,
        record.provider_model,
        record.provider_model_source,
        int(record.real_provider_success),
        record.real_provider_smoke_status,
        record.stop_reason,
        int(record.scenario_generated),
        int(record.party_generated),
        int(record.loop_ran),
        int(record.max_rounds_reached),
        int(record.provider_called),
        int(record.generation_provider_call_count),
        int(record.run_provider_call_count),
        int(record.total_provider_call_count),
        int(record.retry_count),
        int(record.raw_provider_body_persisted),
        int(record.db_written),
        int(record.review_enqueued),
        int(record.canonical_state_mutated),
        int(record.table_loop_used),
        int(record.behavior_memory_updated),
        record.artifact_run_json_path,
        record.artifact_preview_md_path,
        record.artifact_report_html_path,
        record.artifact_replay_viewer_path,
        record.sanitized_summary_json,
    )


def _read_only_uri(path: Path) -> str:
    return f"{path.resolve().as_uri()}?mode=ro"


def _row_payload(row: Sequence[object]) -> dict[str, object]:
    return {
        "id": int(row[0]),
        "run_fingerprint": str(row[1]),
        "created_at_utc": str(row[2]),
        "display_locale": str(row[3]),
        "provider_preset": str(row[4] or ""),
        "provider_model": str(row[5] or ""),
        "provider_model_source": str(row[6] or ""),
        "real_provider_success": bool(row[7]),
        "real_provider_smoke_status": str(row[8] or ""),
        "stop_reason": str(row[9] or ""),
        "scenario_generated": bool(row[10]),
        "party_generated": bool(row[11]),
        "loop_ran": bool(row[12]),
        "max_rounds_reached": bool(row[13]),
        "provider_called": bool(row[14]),
        "generation_provider_call_count": int(row[15] or 0),
        "run_provider_call_count": int(row[16] or 0),
        "total_provider_call_count": int(row[17] or 0),
        "retry_count": int(row[18] or 0),
        "raw_provider_body_persisted": bool(row[19]),
        "db_written": bool(row[20]),
        "review_enqueued": bool(row[21]),
        "canonical_state_mutated": bool(row[22]),
        "table_loop_used": bool(row[23]),
        "behavior_memory_updated": bool(row[24]),
        "artifact_run_json_path": str(row[25] or ""),
        "artifact_preview_md_path": str(row[26] or ""),
        "artifact_report_html_path": str(row[27] or ""),
        "artifact_replay_viewer_path": str(row[28] or ""),
        "sanitized_summary_json": str(row[29] or ""),
    }
