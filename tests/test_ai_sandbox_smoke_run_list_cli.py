from __future__ import annotations

import io
import json
import sqlite3
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_run_persistence import (
    build_sandbox_run_record_from_artifact,
)
from coc_runner.infrastructure.ai_sandbox_run_persistence_sqlite import (
    persist_sandbox_run_record,
)
from scripts.list_ai_sandbox_smoke_runs import run


ACK_ARGS = (
    "--sandbox-only-ack",
    "--dev-db-only-ack",
    "--read-only-ack",
    "--no-production-db",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
    "--no-behavior-memory",
)


def test_cli_creates_json_report(tmp_path: Path) -> None:
    result = _run_cli(tmp_path)

    assert result["json_path"].exists()


def test_cli_creates_markdown_report(tmp_path: Path) -> None:
    result = _run_cli(tmp_path)

    assert result["md_path"].exists()


def test_cli_creates_html_report(tmp_path: Path) -> None:
    result = _run_cli(tmp_path)

    assert result["html_path"].exists()


@pytest.mark.parametrize(
    "missing_ack",
    (
        "--sandbox-only-ack",
        "--dev-db-only-ack",
        "--read-only-ack",
    ),
)
def test_cli_requires_core_ack_flags(tmp_path: Path, missing_ack: str) -> None:
    db_path = _db_with_record(tmp_path)
    output_dir = tmp_path / "reports"
    args = [
        "--db-path",
        str(db_path),
        "--output-dir",
        str(output_dir),
        "--limit",
        "20",
        *(ack for ack in ACK_ARGS if ack != missing_ack),
    ]
    stdout = io.StringIO()
    stderr = io.StringIO()

    code = run(args, stdout=stdout, stderr=stderr)

    assert code == 2
    assert stdout.getvalue() == ""
    assert missing_ack in stderr.getvalue()


def test_cli_rejects_data_coc_runner_db(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    code = run(
        [
            "--db-path",
            "data/coc_runner.db",
            "--output-dir",
            str(tmp_path / "reports"),
            *ACK_ARGS,
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert code == 2
    assert "production DB path is forbidden" in stderr.getvalue()


def test_cli_does_not_write_db(tmp_path: Path) -> None:
    db_path = _db_with_record(tmp_path)
    before_size = db_path.stat().st_size

    result = _run_cli(tmp_path, db_path=db_path)

    assert db_path.stat().st_size == before_size
    assert result["payload"]["db_written"] is False


def test_json_report_has_read_only_safety_flags(tmp_path: Path) -> None:
    payload = _run_cli(tmp_path)["report"]

    assert payload["read_only"] is True
    assert payload["dev_db_only"] is True
    assert payload["production_db_touched"] is False
    assert payload["db_written"] is False
    assert payload["review_enqueued"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False


def test_json_report_has_aggregate_fields(tmp_path: Path) -> None:
    payload = _run_cli(tmp_path)["report"]

    assert payload["successful_real_provider_runs"] == 1
    assert payload["failed_or_incomplete_runs"] == 0
    assert payload["provider_models_seen"] == ["qwen2.5:1.5b"]
    assert payload["latest_run_fingerprint"] == "run-fingerprint-48b"
    assert payload["latest_stop_reason"] == "max_rounds_reached"


def test_markdown_contains_required_index_copy(tmp_path: Path) -> None:
    result = _run_cli(tmp_path)
    markdown = result["md_path"].read_text(encoding="utf-8")

    assert "AI 沙盒 smoke run 索引" in markdown
    assert "Dev-only" in markdown
    assert "Read-only" in markdown
    assert "qwen2.5:1.5b" in markdown


def test_html_contains_required_index_copy_and_table_fields(tmp_path: Path) -> None:
    result = _run_cli(tmp_path)
    html = result["html_path"].read_text(encoding="utf-8")

    assert "AI Sandbox Smoke Run Index" in html
    assert "AI 沙盒 smoke run 索引" in html
    assert "Dev-only" in html
    assert "Read-only" in html
    assert "No production DB" in html
    assert "qwen2.5:1.5b" in html
    assert "max_rounds_reached" in html
    assert "real_provider_success" in html
    assert "raw_provider_body_persisted" in html
    assert "artifact path labels" in html


def test_html_has_no_script_external_js_or_remote_image(tmp_path: Path) -> None:
    result = _run_cli(tmp_path)
    html = result["html_path"].read_text(encoding="utf-8").casefold()

    assert "<script" not in html
    assert "src=" not in html
    assert "<img" not in html
    assert "http://" not in html
    assert "https://" not in html


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "enqueue_review",
        "canonical_progression",
    ),
)
def test_cli_flags_forbidden_markers_in_stored_sanitized_summary(
    tmp_path: Path,
    marker: str,
) -> None:
    db_path = _db_with_record(tmp_path)
    _poison_sanitized_summary(db_path, marker)

    payload = _run_cli(tmp_path, db_path=db_path)["report"]

    assert payload["read_status"] == "unsafe_sanitized_summary_marker_found"
    assert payload["unsafe_sanitized_summary_marker_found"] is True
    assert payload["records"][0]["unsafe_sanitized_summary_marker_found"] is True


def test_missing_db_writes_safe_missing_db_report(tmp_path: Path) -> None:
    db_path = tmp_path / "missing.sqlite"

    result = _run_cli(tmp_path, db_path=db_path)

    assert result["report"]["read_status"] == "missing_db"
    assert result["report"]["record_count"] == 0
    assert result["report"]["db_written"] is False
    assert not db_path.exists()


def test_empty_db_writes_zero_record_report(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.sqlite"
    sqlite3.connect(db_path).close()

    result = _run_cli(tmp_path, db_path=db_path)

    assert result["report"]["read_status"] == "empty"
    assert result["report"]["record_count"] == 0
    assert result["report"]["db_written"] is False


def test_source_has_no_production_service_imports() -> None:
    source_paths = (
        Path("src/coc_runner/application/ai_sandbox_run_index_report.py"),
        Path("src/coc_runner/infrastructure/ai_sandbox_run_persistence_sqlite.py"),
        Path("scripts/list_ai_sandbox_smoke_runs.py"),
    )
    import_lines = "\n".join(
        line.strip()
        for path in source_paths
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith(("import ", "from "))
    )

    assert "SessionLocal" not in import_lines
    assert "database" not in import_lines
    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "table_loop" not in import_lines
    assert "canonical" not in import_lines


def _run_cli(tmp_path: Path, *, db_path: Path | None = None) -> dict[str, object]:
    actual_db_path = db_path or _db_with_record(tmp_path)
    output_dir = tmp_path / "reports"
    stdout = io.StringIO()
    stderr = io.StringIO()

    code = run(
        [
            "--db-path",
            str(actual_db_path),
            "--output-dir",
            str(output_dir),
            "--limit",
            "20",
            *ACK_ARGS,
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert code == 0
    assert stderr.getvalue() == ""
    payload = json.loads(stdout.getvalue())
    json_path = output_dir / "ai-sandbox-smoke-run-index-report.json"
    md_path = output_dir / "ai-sandbox-smoke-run-index-report.md"
    html_path = output_dir / "ai-sandbox-smoke-run-index-report.html"
    return {
        "payload": payload,
        "report": json.loads(json_path.read_text(encoding="utf-8")),
        "json_path": json_path,
        "md_path": md_path,
        "html_path": html_path,
    }


def _db_with_record(tmp_path: Path) -> Path:
    db_path = tmp_path / "ai-sandbox-run-index.sqlite"
    persist_sandbox_run_record(db_path, _record())
    return db_path


def _poison_sanitized_summary(db_path: Path, marker: str) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            UPDATE ai_sandbox_run_index
            SET sanitized_summary_json = ?
            WHERE run_fingerprint = ?
            """,
            (f'{{"unsafe":"{marker}"}}', "run-fingerprint-48b"),
        )


def _record():
    return build_sandbox_run_record_from_artifact(_run_json(), _artifact_paths())


def _run_json() -> dict[str, object]:
    return {
        "run_fingerprint": "run-fingerprint-48b",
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
        "run_json": "build-artifacts/phase48b/run.json",
        "preview_md": "build-artifacts/phase48b/preview.md",
        "report_html": "build-artifacts/phase48b/report.html",
        "replay_viewer": "build-artifacts/phase48b/replay.html",
    }
