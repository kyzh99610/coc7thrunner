from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from scripts.run_provider_full_auto_real_mode_fake_server_smoke import (
    run,
    run_fake_server_smoke,
)
from scripts.visual_smoke_provider_full_auto_report import scan_html_source


class FakeServerSmokeResult:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.run_json_path = Path(str(payload["run_json_path"]))
        self.preview_md_path = Path(str(payload["preview_md_path"]))
        self.summary_md_path = Path(str(payload["summary_md_path"]))
        self.report_html_path = Path(str(payload["report_html_path"]))
        self.smoke_json_path = Path(str(payload["smoke_json_path"]))
        self.smoke_md_path = Path(str(payload["smoke_md_path"]))
        self.run_json = json.loads(self.run_json_path.read_text(encoding="utf-8"))
        self.preview_md = self.preview_md_path.read_text(encoding="utf-8")
        self.summary_md = self.summary_md_path.read_text(encoding="utf-8")
        self.report_html = self.report_html_path.read_text(encoding="utf-8")
        self.smoke_json = json.loads(self.smoke_json_path.read_text(encoding="utf-8"))
        self.smoke_md = self.smoke_md_path.read_text(encoding="utf-8")


def test_fake_server_smoke_helper_runs_full_auto_real_provider_shaped_path(
    tmp_path: Path,
) -> None:
    result = _run_smoke(tmp_path)

    assert result.payload["ok"] is True
    assert result.run_json["provider_mode"] == "real_provider_flag_fake_server"
    assert result.run_json["players"] == 3
    assert result.run_json["max_rounds"] == 2


def test_fake_server_smoke_cli_writes_json_stdout(tmp_path: Path) -> None:
    stdout = io.StringIO()
    code = run(
        [
            "--output-dir",
            str(tmp_path / "phase24e"),
            "--players",
            "2",
            "--max-rounds",
            "2",
            "--skip-screenshot",
        ],
        stdout=stdout,
    )

    payload = json.loads(stdout.getvalue())
    assert code == 0
    assert payload["ok"] is True
    assert payload["only_fake_http_server_touched"] is True


def test_fake_server_smoke_artifacts_are_written(tmp_path: Path) -> None:
    result = _run_smoke(tmp_path)

    assert result.run_json_path.exists()
    assert result.preview_md_path.exists()
    assert result.summary_md_path.exists()
    assert result.report_html_path.exists()
    assert result.smoke_json_path.exists()
    assert result.smoke_md_path.exists()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("real_provider_mode", True),
        ("actual_http_transport", True),
        ("test_http_server", True),
        ("fake_server_evidence_not_real_success", True),
        ("real_network_call", False),
        ("raw_provider_body_persisted", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_json_artifact_marks_fake_server_boundaries(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    result = _run_smoke(tmp_path)

    assert result.run_json[field] == expected


def test_fake_server_call_count_and_actor_order_are_deterministic(tmp_path: Path) -> None:
    result = _run_smoke(tmp_path, players=3, max_rounds=2)

    assert result.payload["fake_server_call_count"] == 8
    assert result.run_json["provider_call_count"] == 8
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
    ]


def test_no_retry_and_normal_stop_reason(tmp_path: Path) -> None:
    result = _run_smoke(tmp_path)

    assert result.run_json["retry_count"] == 0
    assert result.run_json["retry_used"] is False
    assert result.run_json["stop_reason"] == "max_rounds_reached"


def test_kp_fake_server_failure_stops_before_players(tmp_path: Path) -> None:
    result = _run_smoke(tmp_path, fake_server_mode="kp_provider_error")

    assert result.run_json["stop_reason"] == "provider_error"
    assert result.run_json["actor_call_order"] == ["keeper"]


def test_pl_fake_server_failure_skips_later_players(tmp_path: Path) -> None:
    result = _run_smoke(tmp_path, fake_server_mode="pl1_safety_stop")

    assert result.run_json["stop_reason"] == "safety_stop"
    assert result.run_json["actor_call_order"] == ["keeper", "investigator-1"]


def test_http_500_produces_safe_stop_artifact(tmp_path: Path) -> None:
    result = _run_smoke(tmp_path, fake_server_mode="http_500")

    assert result.run_json["stop_reason"] == "provider_error"
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert "raw_provider_envelope" not in _artifact_text_without_allowed_boundaries(result)


def test_invalid_json_produces_safe_stop_artifact(tmp_path: Path) -> None:
    result = _run_smoke(tmp_path, fake_server_mode="invalid_json")

    assert result.run_json["stop_reason"] in {"invalid_json", "provider_error"}
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert "raw_provider_envelope" not in _artifact_text_without_allowed_boundaries(result)


def test_unsafe_marker_produces_safety_stop_artifact(tmp_path: Path) -> None:
    result = _run_smoke(tmp_path, fake_server_mode="unsafe_marker")

    assert result.run_json["stop_reason"] == "safety_stop"
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert "raw_context" not in _artifact_text_without_allowed_boundaries(result)


@pytest.mark.parametrize(
    "required_text",
    (
        "Provider-backed full-auto AI Sandbox",
        "real-provider mode",
        "actual HTTP transport",
        "test HTTP server",
        "fake-server evidence, not real provider success",
        "real_network_call=false",
        "raw_provider_body_persisted=false",
        "Sandbox only",
        "Not authoritative",
        "No DB write",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
        "Requires human review for handoff",
    ),
)
def test_generated_report_html_contains_fake_server_wording(
    tmp_path: Path,
    required_text: str,
) -> None:
    result = _run_smoke(tmp_path)

    assert required_text in result.report_html


def test_visual_smoke_passes_safe_fake_server_report(tmp_path: Path) -> None:
    result = _run_smoke(tmp_path)

    assert result.smoke_json["success"] is True
    assert result.smoke_json["source_success"] is True
    assert result.smoke_json["screenshot_error"] == "skipped"


def test_visual_smoke_rejects_misleading_real_provider_success_wording(
    tmp_path: Path,
) -> None:
    result = _run_smoke(tmp_path)
    payload = scan_html_source(result.report_html + "\n<p>real provider success</p>")

    assert payload["source_success"] is False
    assert "real provider success" in payload["misleading_phrase_hits"]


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
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_forbidden_markers_absent_from_all_artifacts(
    tmp_path: Path,
    marker: str,
) -> None:
    result = _run_smoke(tmp_path)

    assert marker not in _artifact_text_without_allowed_boundaries(result)


def test_smoke_runner_source_has_no_shim_or_model_process_startup_code() -> None:
    source = Path(
        "scripts/run_provider_full_auto_real_mode_fake_server_smoke.py"
    ).read_text(encoding="utf-8")

    assert "subprocess" not in source.casefold()
    assert "start-process" not in source.casefold()
    assert "ollama" not in source.casefold()
    assert "llama" not in source.casefold()


def test_smoke_runner_source_has_no_production_db_review_or_table_loop_imports() -> None:
    source = Path(
        "scripts/run_provider_full_auto_real_mode_fake_server_smoke.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "provider_runtime",
        "shim",
        "model_process",
        "api",
        "table_loop",
        "db",
        "database",
        "review_service",
        "approve",
        "fastapi",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
    ):
        assert forbidden not in import_tokens


def _run_smoke(
    tmp_path: Path,
    *,
    players: int = 3,
    max_rounds: int = 2,
    fake_server_mode: str = "normal",
) -> FakeServerSmokeResult:
    payload = run_fake_server_smoke(
        output_dir=tmp_path / f"phase24e-{fake_server_mode}",
        players=players,
        max_rounds=max_rounds,
        skip_screenshot=True,
        fake_server_mode=fake_server_mode,
    )
    assert payload["ok"] is True, payload
    return FakeServerSmokeResult(payload)


def _artifact_text_without_allowed_boundaries(result: FakeServerSmokeResult) -> str:
    text = "\n".join(
        (
            json.dumps(result.run_json, ensure_ascii=False, sort_keys=True),
            result.preview_md,
            result.summary_md,
            result.report_html,
            json.dumps(result.smoke_json, ensure_ascii=False, sort_keys=True),
            result.smoke_md,
        )
    )
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-run",
        "review_enqueued": "review-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "canonical_state_mutated": "canonical-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "raw_provider_body_persisted=false": "raw-provider-body-false-boundary",
        "fake_server_evidence_not_real_success": "fake-server-evidence-boundary",
        "fake-server evidence, not real provider success": "fake-server-evidence-boundary",
        "real_network_call": "real-network-boundary-field",
        "actual_http_transport": "actual-http-boundary-field",
        "test_http_server": "test-http-server-boundary-field",
    }
    sanitized = text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized
