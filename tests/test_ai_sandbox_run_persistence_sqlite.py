from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_run_persistence import (
    build_sandbox_run_record_from_artifact,
)
from coc_runner.infrastructure.ai_sandbox_run_persistence_sqlite import (
    DEFAULT_SANDBOX_RUN_INDEX_DB_PATH,
    list_sandbox_run_records,
    persist_sandbox_run_record,
    validate_dev_sandbox_db_path,
)
from scripts.persist_ai_sandbox_smoke_run import run


ACK_ARGS = (
    "--sandbox-only-ack",
    "--dev-db-only-ack",
    "--no-raw-provider-body",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
    "--no-behavior-memory",
)


def test_sqlite_table_created_in_tmp_path(tmp_path: Path) -> None:
    db_path = tmp_path / "phase48a" / "ai-sandbox-run-index.sqlite"

    persist_sandbox_run_record(db_path, _record())

    assert db_path.exists()


def test_sqlite_record_inserted(tmp_path: Path) -> None:
    result = persist_sandbox_run_record(
        tmp_path / "ai-sandbox-run-index.sqlite",
        _record(),
    )

    assert result.record_inserted is True
    assert result.existing_record is False
    assert result.run_fingerprint == "run-fingerprint-48a"
    assert result.db_written is True


def test_sqlite_duplicate_run_fingerprint_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "ai-sandbox-run-index.sqlite"

    first = persist_sandbox_run_record(db_path, _record())
    second = persist_sandbox_run_record(db_path, _record())

    assert first.record_inserted is True
    assert second.record_inserted is False
    assert second.existing_record is True
    assert second.row_id == first.row_id


def test_sqlite_list_records_returns_inserted_record(tmp_path: Path) -> None:
    db_path = tmp_path / "ai-sandbox-run-index.sqlite"
    persist_sandbox_run_record(db_path, _record())

    records = list_sandbox_run_records(db_path)

    assert len(records) == 1
    assert records[0].run_fingerprint == "run-fingerprint-48a"
    assert records[0].provider_model == "qwen2.5:1.5b"
    assert records[0].real_provider_success is True
    assert records[0].max_rounds_reached is True


def test_default_db_path_is_dev_only_build_artifact_path() -> None:
    normalized = str(DEFAULT_SANDBOX_RUN_INDEX_DB_PATH).replace("\\", "/")

    assert normalized.startswith("build-artifacts/local-model-baseline/phase48a/")
    assert "data/coc_runner.db" not in normalized.casefold()


def test_db_path_rejects_production_database_path() -> None:
    with pytest.raises(ValueError):
        validate_dev_sandbox_db_path("data/coc_runner.db")


def test_cli_rejects_data_coc_runner_db_by_default(tmp_path: Path) -> None:
    run_json = _write_run_json(tmp_path)
    stdout = io.StringIO()
    stderr = io.StringIO()

    code = run(
        [
            "--run-json",
            str(run_json),
            "--db-path",
            "data/coc_runner.db",
            "--output-dir",
            str(tmp_path / "out"),
            *ACK_ARGS,
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert code == 2
    assert "production DB path is forbidden" in stderr.getvalue()
    assert stdout.getvalue() == ""


def test_cli_writes_dev_only_db_when_ack_flags_present(tmp_path: Path) -> None:
    run_json = _write_run_json(tmp_path)
    db_path = tmp_path / "phase48a" / "ai-sandbox-run-index.sqlite"
    output_dir = tmp_path / "reports"
    stdout = io.StringIO()
    stderr = io.StringIO()

    code = run(
        [
            "--run-json",
            str(run_json),
            "--db-path",
            str(db_path),
            "--artifact-preview-md",
            str(tmp_path / "preview.md"),
            "--artifact-report-html",
            str(tmp_path / "report.html"),
            "--artifact-replay-viewer",
            str(tmp_path / "replay.html"),
            "--output-dir",
            str(output_dir),
            *ACK_ARGS,
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert code == 0
    assert stderr.getvalue() == ""
    assert db_path.exists()
    payload = json.loads(stdout.getvalue())
    assert payload["db_written"] is True
    assert payload["record_inserted"] is True
    assert payload["run_fingerprint"] == "run-fingerprint-48a"


def test_cli_output_report_preserves_non_authoritative_boundaries(
    tmp_path: Path,
) -> None:
    run_json = _write_run_json(tmp_path)
    db_path = tmp_path / "ai-sandbox-run-index.sqlite"
    output_dir = tmp_path / "reports"

    code = run(
        [
            "--run-json",
            str(run_json),
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            *ACK_ARGS,
        ],
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )

    assert code == 0
    report = json.loads(
        (output_dir / "ai-sandbox-run-persistence-report.json").read_text(
            encoding="utf-8"
        )
    )
    assert report["db_written"] is True
    assert report["canonical_state_mutated"] is False
    assert report["review_enqueued"] is False
    assert report["table_loop_used"] is False
    assert report["behavior_memory_updated"] is False
    assert report["raw_provider_body_persisted"] is False
    assert report["production_db_touched"] is False


def test_persistence_source_has_no_production_orchestration_imports() -> None:
    source_paths = (
        Path("src/coc_runner/application/ai_sandbox_run_persistence.py"),
        Path("src/coc_runner/infrastructure/ai_sandbox_run_persistence_sqlite.py"),
        Path("scripts/persist_ai_sandbox_smoke_run.py"),
    )
    import_lines = "\n".join(
        line.strip()
        for path in source_paths
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith(("import ", "from "))
    )

    assert "table_loop" not in import_lines
    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "canonical" not in import_lines
    assert "SessionLocal" not in import_lines
    assert "coc_runner.db" not in import_lines


def _record():
    return build_sandbox_run_record_from_artifact(_run_json(), _artifact_paths())


def _write_run_json(tmp_path: Path) -> Path:
    path = tmp_path / "generated-provider-full-auto-run.json"
    path.write_text(
        json.dumps(_run_json(), ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    return path


def _run_json() -> dict[str, object]:
    return {
        "run_fingerprint": "run-fingerprint-48a",
        "display_locale": "zh-CN",
        "provider_preset": "ollama-generate",
        "provider_model": "qwen2.5:1.5b",
        "provider_model_source": "ollama_tags",
        "real_provider_success": True,
        "real_provider_smoke_status": "completed",
        "stop_reason": "max_rounds_reached",
        "scenario_generated": True,
        "party_generated": True,
        "loop_ran": True,
        "max_rounds_reached": True,
        "provider_called": True,
        "generation_provider_call_count": 2,
        "run_provider_call_count": 3,
        "total_provider_call_count": 5,
        "retry_count": 0,
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _artifact_paths() -> dict[str, str]:
    return {
        "run_json": "build-artifacts/phase48a/run.json",
        "preview_md": "build-artifacts/phase48a/preview.md",
        "report_html": "build-artifacts/phase48a/report.html",
        "replay_viewer": "build-artifacts/phase48a/replay.html",
    }
