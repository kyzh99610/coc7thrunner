from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


JsonObject = dict[str, Any]

FORBIDDEN_SANITIZED_SUMMARY_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)


class SandboxRunPersistenceError(ValueError):
    """Raised when a sandbox run record is unsafe for dev-only persistence."""


@dataclass(frozen=True)
class SandboxRunRecord:
    run_fingerprint: str
    created_at_utc: str
    display_locale: str
    provider_preset: str
    provider_model: str
    provider_model_source: str
    real_provider_success: bool
    real_provider_smoke_status: str
    stop_reason: str
    scenario_generated: bool
    party_generated: bool
    loop_ran: bool
    max_rounds_reached: bool
    provider_called: bool
    generation_provider_call_count: int
    run_provider_call_count: int
    total_provider_call_count: int
    retry_count: int
    raw_provider_body_persisted: bool
    db_written: bool
    review_enqueued: bool
    canonical_state_mutated: bool
    table_loop_used: bool
    behavior_memory_updated: bool
    artifact_run_json_path: str
    artifact_preview_md_path: str
    artifact_report_html_path: str
    artifact_replay_viewer_path: str
    sanitized_summary_json: str

    def to_payload(self) -> JsonObject:
        return {
            "run_fingerprint": self.run_fingerprint,
            "created_at_utc": self.created_at_utc,
            "display_locale": self.display_locale,
            "provider_preset": self.provider_preset,
            "provider_model": self.provider_model,
            "provider_model_source": self.provider_model_source,
            "real_provider_success": self.real_provider_success,
            "real_provider_smoke_status": self.real_provider_smoke_status,
            "stop_reason": self.stop_reason,
            "scenario_generated": self.scenario_generated,
            "party_generated": self.party_generated,
            "loop_ran": self.loop_ran,
            "max_rounds_reached": self.max_rounds_reached,
            "provider_called": self.provider_called,
            "generation_provider_call_count": self.generation_provider_call_count,
            "run_provider_call_count": self.run_provider_call_count,
            "total_provider_call_count": self.total_provider_call_count,
            "retry_count": self.retry_count,
            "raw_provider_body_persisted": self.raw_provider_body_persisted,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "canonical_state_mutated": self.canonical_state_mutated,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
            "artifact_run_json_path": self.artifact_run_json_path,
            "artifact_preview_md_path": self.artifact_preview_md_path,
            "artifact_report_html_path": self.artifact_report_html_path,
            "artifact_replay_viewer_path": self.artifact_replay_viewer_path,
            "sanitized_summary_json": self.sanitized_summary_json,
        }


@dataclass(frozen=True)
class SandboxRunRecordSummary:
    id: int
    run_fingerprint: str
    created_at_utc: str
    display_locale: str
    provider_preset: str
    provider_model: str
    real_provider_success: bool
    stop_reason: str
    max_rounds_reached: bool
    total_provider_call_count: int


def build_sandbox_run_record_from_artifact(
    run_json: Mapping[str, Any],
    artifact_paths: Mapping[str, Any],
) -> SandboxRunRecord:
    run_fingerprint = _required_text(
        run_json.get("run_fingerprint") or run_json.get("integrated_fingerprint"),
        field="run_fingerprint",
    )
    created_at_utc = _utc_now_label()
    sanitized_summary = {
        "run_fingerprint": run_fingerprint,
        "display_locale": _text(run_json.get("display_locale") or "zh-CN"),
        "provider_preset": _text(run_json.get("provider_preset")),
        "provider_model": _text(run_json.get("provider_model")),
        "provider_model_source": _text(run_json.get("provider_model_source")),
        "real_provider_success": _bool(run_json.get("real_provider_success")),
        "real_provider_smoke_status": _text(
            run_json.get("real_provider_smoke_status")
        ),
        "stop_reason": _text(run_json.get("stop_reason")),
        "scenario_generated": _bool(run_json.get("scenario_generated")),
        "party_generated": _bool(run_json.get("party_generated")),
        "loop_ran": _bool(run_json.get("loop_ran")),
        "max_rounds_reached": _bool(run_json.get("max_rounds_reached")),
        "provider_called": _bool(run_json.get("provider_called")),
        "generation_provider_call_count": _int(
            run_json.get("generation_provider_call_count")
        ),
        "run_provider_call_count": _int(run_json.get("run_provider_call_count")),
        "total_provider_call_count": _int(run_json.get("total_provider_call_count")),
        "retry_count": _int(run_json.get("retry_count")),
        "raw_provider_body_persisted": _bool(
            run_json.get("raw_provider_body_persisted")
        ),
        "db_written": _bool(run_json.get("db_written")),
        "review_enqueued": _bool(run_json.get("review_enqueued")),
        "canonical_state_mutated": _bool(run_json.get("canonical_state_mutated")),
        "table_loop_used": _bool(run_json.get("table_loop_used")),
        "behavior_memory_updated": _bool(run_json.get("behavior_memory_updated")),
        "artifact_paths": _artifact_paths_payload(artifact_paths),
    }
    sanitized_summary_json = json.dumps(
        sanitized_summary,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    record = SandboxRunRecord(
        run_fingerprint=run_fingerprint,
        created_at_utc=created_at_utc,
        display_locale=sanitized_summary["display_locale"],
        provider_preset=sanitized_summary["provider_preset"],
        provider_model=sanitized_summary["provider_model"],
        provider_model_source=sanitized_summary["provider_model_source"],
        real_provider_success=sanitized_summary["real_provider_success"],
        real_provider_smoke_status=sanitized_summary["real_provider_smoke_status"],
        stop_reason=sanitized_summary["stop_reason"],
        scenario_generated=sanitized_summary["scenario_generated"],
        party_generated=sanitized_summary["party_generated"],
        loop_ran=sanitized_summary["loop_ran"],
        max_rounds_reached=sanitized_summary["max_rounds_reached"],
        provider_called=sanitized_summary["provider_called"],
        generation_provider_call_count=sanitized_summary[
            "generation_provider_call_count"
        ],
        run_provider_call_count=sanitized_summary["run_provider_call_count"],
        total_provider_call_count=sanitized_summary["total_provider_call_count"],
        retry_count=sanitized_summary["retry_count"],
        raw_provider_body_persisted=sanitized_summary["raw_provider_body_persisted"],
        db_written=sanitized_summary["db_written"],
        review_enqueued=sanitized_summary["review_enqueued"],
        canonical_state_mutated=sanitized_summary["canonical_state_mutated"],
        table_loop_used=sanitized_summary["table_loop_used"],
        behavior_memory_updated=sanitized_summary["behavior_memory_updated"],
        artifact_run_json_path=sanitized_summary["artifact_paths"]["run_json"],
        artifact_preview_md_path=sanitized_summary["artifact_paths"]["preview_md"],
        artifact_report_html_path=sanitized_summary["artifact_paths"]["report_html"],
        artifact_replay_viewer_path=sanitized_summary["artifact_paths"][
            "replay_viewer"
        ],
        sanitized_summary_json=sanitized_summary_json,
    )
    validate_sandbox_run_record(record)
    return record


def validate_sandbox_run_record(record: SandboxRunRecord) -> None:
    if not record.run_fingerprint.strip():
        raise SandboxRunPersistenceError("run_fingerprint is required")
    if record.raw_provider_body_persisted:
        raise SandboxRunPersistenceError("raw provider body persistence is forbidden")
    if record.canonical_state_mutated:
        raise SandboxRunPersistenceError("canonical mutation is forbidden")
    if record.review_enqueued:
        raise SandboxRunPersistenceError("review enqueue is forbidden")
    if record.table_loop_used:
        raise SandboxRunPersistenceError("table-loop use is forbidden")
    if record.behavior_memory_updated:
        raise SandboxRunPersistenceError("behavior memory update is forbidden")
    unsafe_marker = scan_sanitized_summary_forbidden_marker(
        record.sanitized_summary_json
    )
    if unsafe_marker:
        raise SandboxRunPersistenceError(f"forbidden marker found: {unsafe_marker}")


def scan_sanitized_summary_forbidden_marker(value: str) -> str | None:
    normalized = str(value or "").casefold()
    for marker in FORBIDDEN_SANITIZED_SUMMARY_MARKERS:
        if marker.casefold() in normalized:
            return marker
    return None


def _artifact_paths_payload(artifact_paths: Mapping[str, Any]) -> dict[str, str]:
    return {
        "run_json": _text(artifact_paths.get("run_json")),
        "preview_md": _text(artifact_paths.get("preview_md")),
        "report_html": _text(artifact_paths.get("report_html")),
        "replay_viewer": _text(
            artifact_paths.get("replay_viewer")
            or artifact_paths.get("replay_html")
        ),
    }


def _required_text(value: Any, *, field: str) -> str:
    text = _text(value)
    if not text:
        raise SandboxRunPersistenceError(f"{field} is required")
    return text


def _text(value: Any) -> str:
    return str(value or "").strip()


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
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


def _utc_now_label() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
