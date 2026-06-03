from __future__ import annotations

import json
from copy import deepcopy

import pytest

from coc_runner.application.ai_sandbox_run_persistence import (
    SandboxRunPersistenceError,
    build_sandbox_run_record_from_artifact,
    validate_sandbox_run_record,
)


def test_build_record_from_successful_real_provider_artifact() -> None:
    record = build_sandbox_run_record_from_artifact(_run_json(), _artifact_paths())

    assert record.run_fingerprint == "run-fingerprint-48a"
    assert record.provider_preset == "ollama-generate"
    assert record.provider_model == "qwen2.5:1.5b"
    assert record.real_provider_success is True
    assert record.max_rounds_reached is True
    assert record.raw_provider_body_persisted is False
    assert record.artifact_report_html_path.endswith("report.html")


def test_record_sanitized_summary_is_json_first() -> None:
    record = build_sandbox_run_record_from_artifact(_run_json(), _artifact_paths())

    payload = json.loads(record.sanitized_summary_json)
    assert payload["provider_model"] == "qwen2.5:1.5b"
    assert payload["artifact_paths"]["replay_viewer"].endswith("replay.html")


@pytest.mark.parametrize(
    "field",
    (
        "raw_provider_body_persisted",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ),
)
def test_rejects_unsafe_boundary_true(field: str) -> None:
    payload = _run_json()
    payload[field] = True

    with pytest.raises(SandboxRunPersistenceError):
        build_sandbox_run_record_from_artifact(payload, _artifact_paths())


@pytest.mark.parametrize(
    "marker",
    (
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
    ),
)
def test_rejects_forbidden_marker_in_sanitized_summary(marker: str) -> None:
    payload = _run_json()
    payload["provider_model"] = marker

    with pytest.raises(SandboxRunPersistenceError):
        build_sandbox_run_record_from_artifact(payload, _artifact_paths())


def test_validate_record_accepts_safe_record() -> None:
    record = build_sandbox_run_record_from_artifact(_run_json(), _artifact_paths())

    validate_sandbox_run_record(record)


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
