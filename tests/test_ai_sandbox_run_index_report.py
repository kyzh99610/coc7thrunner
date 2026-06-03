from __future__ import annotations

import sqlite3
from pathlib import Path

from coc_runner.application.ai_sandbox_run_index_report import (
    build_sandbox_run_index_report,
    render_sandbox_run_index_markdown,
)
from coc_runner.application.ai_sandbox_run_persistence import (
    build_sandbox_run_record_from_artifact,
)
from coc_runner.infrastructure.ai_sandbox_run_persistence_sqlite import (
    list_sandbox_run_record_payloads_read_only,
    persist_sandbox_run_record,
)


def test_report_helper_lists_inserted_dev_db_record(tmp_path: Path) -> None:
    report = _build_report(tmp_path)

    assert report["record_count"] == 1
    assert report["records"][0]["run_fingerprint"] == "run-fingerprint-48b"


def test_report_includes_provider_model(tmp_path: Path) -> None:
    report = _build_report(tmp_path)

    assert report["records"][0]["provider_model"] == "qwen2.5:1.5b"


def test_report_includes_real_provider_success(tmp_path: Path) -> None:
    report = _build_report(tmp_path)

    assert report["records"][0]["real_provider_success"] is True


def test_report_includes_stop_reason(tmp_path: Path) -> None:
    report = _build_report(tmp_path)

    assert report["records"][0]["stop_reason"] == "max_rounds_reached"


def test_report_includes_max_rounds_reached(tmp_path: Path) -> None:
    report = _build_report(tmp_path)

    assert report["records"][0]["max_rounds_reached"] is True


def test_report_includes_raw_provider_body_persisted_false(tmp_path: Path) -> None:
    report = _build_report(tmp_path)

    assert report["records"][0]["raw_provider_body_persisted"] is False


def test_report_includes_artifact_path_labels(tmp_path: Path) -> None:
    report = _build_report(tmp_path)

    artifact_paths = report["records"][0]["artifact_paths"]
    assert artifact_paths["run_json"].endswith("run.json")
    assert artifact_paths["preview_md"].endswith("preview.md")
    assert artifact_paths["report_html"].endswith("report.html")
    assert artifact_paths["replay_viewer"].endswith("replay.html")


def test_report_honors_limit(tmp_path: Path) -> None:
    db_path = tmp_path / "ai-sandbox-run-index.sqlite"
    persist_sandbox_run_record(db_path, _record("run-fingerprint-1"))
    persist_sandbox_run_record(db_path, _record("run-fingerprint-2"))

    records = list_sandbox_run_record_payloads_read_only(db_path, limit=1)
    report = build_sandbox_run_index_report(
        db_path=str(db_path),
        records=records,
        limit=1,
    )

    assert report["record_count"] == 1
    assert report["limit"] == 1


def test_missing_db_returns_safe_missing_db_report(tmp_path: Path) -> None:
    db_path = tmp_path / "missing.sqlite"
    report = build_sandbox_run_index_report(
        db_path=str(db_path),
        records=[],
        limit=20,
        read_status="missing_db",
    )

    assert report["read_status"] == "missing_db"
    assert report["record_count"] == 0
    assert report["db_written"] is False
    assert report["production_db_touched"] is False


def test_empty_db_returns_zero_records_safely(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.sqlite"
    sqlite3.connect(db_path).close()

    records = list_sandbox_run_record_payloads_read_only(db_path)
    report = build_sandbox_run_index_report(
        db_path=str(db_path),
        records=records,
        limit=20,
        read_status="empty",
    )

    assert records == []
    assert report["read_status"] == "empty"
    assert report["record_count"] == 0
    assert report["db_written"] is False


def test_markdown_contains_required_bilingual_read_only_copy(tmp_path: Path) -> None:
    report = _build_report(tmp_path)
    markdown = render_sandbox_run_index_markdown(report)

    assert "AI Sandbox Smoke Run Index" in markdown
    assert "AI 沙盒 smoke run 索引" in markdown
    assert "Dev-only" in markdown
    assert "Read-only" in markdown
    assert "No production DB" in markdown
    assert "No canonical mutation" in markdown
    assert "No review enqueue" in markdown
    assert "No table-loop" in markdown
    assert "No behavior memory update" in markdown


def test_raw_marker_in_sanitized_summary_is_flagged(tmp_path: Path) -> None:
    db_path = _db_with_record(tmp_path)
    _poison_sanitized_summary(db_path, "raw_context")

    report = build_sandbox_run_index_report(
        db_path=str(db_path),
        records=list_sandbox_run_record_payloads_read_only(db_path),
        limit=20,
    )

    assert report["read_status"] == "unsafe_sanitized_summary_marker_found"
    assert report["unsafe_sanitized_summary_marker_found"] is True
    assert report["records"][0]["unsafe_sanitized_summary_marker_found"] is True


def _build_report(tmp_path: Path):
    db_path = _db_with_record(tmp_path)
    return build_sandbox_run_index_report(
        db_path=str(db_path),
        records=list_sandbox_run_record_payloads_read_only(db_path),
        limit=20,
    )


def _db_with_record(tmp_path: Path) -> Path:
    db_path = tmp_path / "ai-sandbox-run-index.sqlite"
    persist_sandbox_run_record(db_path, _record("run-fingerprint-48b"))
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


def _record(run_fingerprint: str):
    return build_sandbox_run_record_from_artifact(
        _run_json(run_fingerprint),
        _artifact_paths(),
    )


def _run_json(run_fingerprint: str) -> dict[str, object]:
    return {
        "run_fingerprint": run_fingerprint,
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
