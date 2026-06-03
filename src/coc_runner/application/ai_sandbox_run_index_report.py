from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from coc_runner.application.ai_sandbox_run_persistence import (
    JsonObject,
    scan_sanitized_summary_forbidden_marker,
)


REPORT_ID = "ai-sandbox-smoke-run-index-report"


def build_sandbox_run_index_report(
    *,
    db_path: str,
    records: Sequence[Mapping[str, Any]],
    limit: int,
    read_status: str = "ok",
) -> JsonObject:
    report_records = [_report_record(record) for record in records]
    marker_found = any(
        bool(record.get("unsafe_sanitized_summary_marker_found"))
        for record in report_records
    )
    status = "unsafe_sanitized_summary_marker_found" if marker_found else read_status
    return {
        "report_id": REPORT_ID,
        "db_path": str(db_path),
        "read_status": status,
        "read_only": True,
        "dev_db_only": True,
        "production_db_touched": False,
        "record_count": len(report_records),
        "limit": int(limit),
        "records": report_records,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "raw_provider_body_persisted": any(
            bool(record.get("raw_provider_body_persisted"))
            for record in report_records
        ),
        "unsafe_sanitized_summary_marker_found": marker_found,
    }


def render_sandbox_run_index_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# AI Sandbox Smoke Run Index",
        "",
        "## AI 沙盒 smoke run 索引",
        "",
        "- Dev-only",
        "- Read-only",
        "- No production DB",
        "- No canonical mutation",
        "- No review enqueue",
        "- No table-loop",
        "- No behavior memory update",
        f"- read_status: `{report.get('read_status')}`",
        f"- db_path: `{report.get('db_path')}`",
        f"- record_count: `{report.get('record_count')}`",
        f"- limit: `{report.get('limit')}`",
        f"- read_only: `{str(bool(report.get('read_only'))).lower()}`",
        f"- dev_db_only: `{str(bool(report.get('dev_db_only'))).lower()}`",
        f"- production_db_touched: `{str(bool(report.get('production_db_touched'))).lower()}`",
        f"- db_written: `{str(bool(report.get('db_written'))).lower()}`",
        f"- review_enqueued: `{str(bool(report.get('review_enqueued'))).lower()}`",
        f"- canonical_state_mutated: `{str(bool(report.get('canonical_state_mutated'))).lower()}`",
        f"- table_loop_used: `{str(bool(report.get('table_loop_used'))).lower()}`",
        f"- behavior_memory_updated: `{str(bool(report.get('behavior_memory_updated'))).lower()}`",
        "",
        "## Runs",
        "",
    ]
    records = list(report.get("records") or [])
    if not records:
        lines.append("- No records found.")
        lines.append("")
        return "\n".join(lines)
    for record in records:
        if not isinstance(record, Mapping):
            continue
        lines.extend(
            (
                f"### {record.get('run_fingerprint')}",
                "",
                f"- created_at_utc: `{record.get('created_at_utc')}`",
                f"- provider_preset: `{record.get('provider_preset')}`",
                f"- provider_model: `{record.get('provider_model')}`",
                f"- real_provider_success: `{_bool_label(record.get('real_provider_success'))}`",
                f"- real_provider_smoke_status: `{record.get('real_provider_smoke_status')}`",
                f"- stop_reason: `{record.get('stop_reason')}`",
                f"- max_rounds_reached: `{_bool_label(record.get('max_rounds_reached'))}`",
                f"- provider_called: `{_bool_label(record.get('provider_called'))}`",
                f"- generation_provider_call_count: `{record.get('generation_provider_call_count')}`",
                f"- run_provider_call_count: `{record.get('run_provider_call_count')}`",
                f"- total_provider_call_count: `{record.get('total_provider_call_count')}`",
                f"- retry_count: `{record.get('retry_count')}`",
                f"- raw_provider_body_persisted: `{_bool_label(record.get('raw_provider_body_persisted'))}`",
                f"- report_html: `{record.get('artifact_paths', {}).get('report_html')}`",
                f"- replay_viewer: `{record.get('artifact_paths', {}).get('replay_viewer')}`",
                "",
            )
        )
    return "\n".join(lines)


def _report_record(record: Mapping[str, Any]) -> JsonObject:
    marker = scan_sanitized_summary_forbidden_marker(
        str(record.get("sanitized_summary_json") or "")
    )
    return {
        "id": _int(record.get("id")),
        "run_fingerprint": _text(record.get("run_fingerprint")),
        "created_at_utc": _text(record.get("created_at_utc")),
        "display_locale": _text(record.get("display_locale")),
        "provider_preset": _text(record.get("provider_preset")),
        "provider_model": _text(record.get("provider_model")),
        "provider_model_source": _text(record.get("provider_model_source")),
        "real_provider_success": _bool(record.get("real_provider_success")),
        "real_provider_smoke_status": _text(
            record.get("real_provider_smoke_status")
        ),
        "stop_reason": _text(record.get("stop_reason")),
        "scenario_generated": _bool(record.get("scenario_generated")),
        "party_generated": _bool(record.get("party_generated")),
        "loop_ran": _bool(record.get("loop_ran")),
        "max_rounds_reached": _bool(record.get("max_rounds_reached")),
        "provider_called": _bool(record.get("provider_called")),
        "generation_provider_call_count": _int(
            record.get("generation_provider_call_count")
        ),
        "run_provider_call_count": _int(record.get("run_provider_call_count")),
        "total_provider_call_count": _int(record.get("total_provider_call_count")),
        "retry_count": _int(record.get("retry_count")),
        "raw_provider_body_persisted": _bool(
            record.get("raw_provider_body_persisted")
        ),
        "db_written": _bool(record.get("db_written")),
        "review_enqueued": _bool(record.get("review_enqueued")),
        "canonical_state_mutated": _bool(record.get("canonical_state_mutated")),
        "table_loop_used": _bool(record.get("table_loop_used")),
        "behavior_memory_updated": _bool(record.get("behavior_memory_updated")),
        "artifact_paths": {
            "run_json": _text(record.get("artifact_run_json_path")),
            "preview_md": _text(record.get("artifact_preview_md_path")),
            "report_html": _text(record.get("artifact_report_html_path")),
            "replay_viewer": _text(record.get("artifact_replay_viewer_path")),
        },
        "unsafe_sanitized_summary_marker_found": marker is not None,
    }


def _bool_label(value: Any) -> str:
    return str(_bool(value)).lower()


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    return str(value or "").strip().casefold() == "true"


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value or "").strip()
    return int(text) if text else 0


def _text(value: Any) -> str:
    return str(value or "").strip()
