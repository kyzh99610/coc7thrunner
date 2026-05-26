from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from scripts.run_provider_full_auto_real_mode_fake_server_smoke import _fake_provider_server
from scripts.run_provider_full_auto_real_provider_manual_smoke import (
    ACK_FLAGS,
    run,
    run_manual_smoke,
)


ACKS = {key: True for key in ACK_FLAGS}


class ManualSmokeResult:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.run_json_path = Path(str(payload.get("run_json_path", "")))
        self.preview_md_path = Path(str(payload.get("preview_md_path", "")))
        self.summary_md_path = Path(str(payload.get("summary_md_path", "")))
        self.report_html_path = Path(str(payload.get("report_html_path", "")))
        self.smoke_md_path = Path(str(payload.get("smoke_md_path", "")))
        self.run_json = (
            json.loads(self.run_json_path.read_text(encoding="utf-8"))
            if self.run_json_path.exists()
            else {}
        )
        self.artifact_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (
                self.run_json_path,
                self.preview_md_path,
                self.summary_md_path,
                self.report_html_path,
                self.smoke_md_path,
            )
            if path.exists()
        )


def test_missing_base_url_skips_without_provider_call(tmp_path: Path) -> None:
    payload = _run_skip(tmp_path, base_url=None)

    assert payload["skipped"] is True
    assert payload["skip_reason"] == "missing_base_url"
    assert payload["provider_called"] is False


@pytest.mark.parametrize(
    ("ack_key", "expected_flag"),
    (
        ("shim_model_already_running_ack", "--shim-model-already-running-ack"),
        ("operator_verified_endpoint_ack", "--operator-verified-endpoint-ack"),
        ("raw_body_never_persisted_ack", "--raw-body-never-persisted-ack"),
    ),
)
def test_missing_required_ack_skips(
    tmp_path: Path,
    ack_key: str,
    expected_flag: str,
) -> None:
    acknowledgements = dict(ACKS)
    acknowledgements[ack_key] = False

    payload = _run_skip(tmp_path, acknowledgements=acknowledgements)

    assert payload["skipped"] is True
    assert payload["skip_reason"] == f"missing_ack:{expected_flag}"


def test_non_localhost_url_rejected(tmp_path: Path) -> None:
    payload = _run_skip(tmp_path, base_url="https://example.com/generate")

    assert payload["skipped"] is True
    assert payload["skip_reason"] == "non_localhost_base_url"


@pytest.mark.parametrize(
    ("players", "reason"),
    ((1, "players_out_of_range"), (5, "players_out_of_range")),
)
def test_players_outside_manual_range_rejected(
    tmp_path: Path,
    players: int,
    reason: str,
) -> None:
    payload = _run_skip(tmp_path, players=players)

    assert payload["skipped"] is True
    assert payload["skip_reason"] == reason


def test_max_rounds_too_high_rejected(tmp_path: Path) -> None:
    payload = _run_skip(tmp_path, max_rounds=3)

    assert payload["skipped"] is True
    assert payload["skip_reason"] == "max_rounds_out_of_manual_range"


def test_skip_report_written(tmp_path: Path) -> None:
    payload = _run_skip(tmp_path, base_url=None)

    assert Path(payload["skip_json_path"]).exists()
    assert Path(payload["skip_md_path"]).exists()
    assert "preflight_not_satisfied" in Path(payload["skip_md_path"]).read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("provider_called", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
    ),
)
def test_skip_report_marks_boundary_fields(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    payload = _run_skip(tmp_path, base_url=None)

    assert payload[field] == expected


def test_fake_server_manual_test_mode_simulates_satisfied_preflight(
    tmp_path: Path,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.payload["ok"] is True
    assert result.payload["skipped"] is False
    assert result.payload["test_http_server"] is True
    assert result.payload["real_provider_called"] is False


def test_satisfied_fake_server_preflight_writes_run_json(tmp_path: Path) -> None:
    assert _run_fake_server_manual_smoke(tmp_path).run_json_path.exists()


def test_satisfied_fake_server_preflight_writes_preview_md(tmp_path: Path) -> None:
    assert _run_fake_server_manual_smoke(tmp_path).preview_md_path.exists()


def test_satisfied_fake_server_preflight_writes_summary_md(tmp_path: Path) -> None:
    assert _run_fake_server_manual_smoke(tmp_path).summary_md_path.exists()


def test_satisfied_fake_server_preflight_writes_html_report(tmp_path: Path) -> None:
    assert _run_fake_server_manual_smoke(tmp_path).report_html_path.exists()


def test_satisfied_fake_server_preflight_writes_visual_smoke_report(
    tmp_path: Path,
) -> None:
    assert _run_fake_server_manual_smoke(tmp_path).smoke_md_path.exists()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("raw_provider_body_persisted", False),
        ("retry_used", False),
        ("process_manager_used", False),
    ),
)
def test_satisfied_fake_server_preflight_preserves_runtime_boundaries(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.run_json[field] == expected


def test_real_manual_smoke_path_does_not_run_in_tests(tmp_path: Path) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert result.payload["test_http_server"] is True
    assert result.payload["real_provider_called"] is False


def test_manual_smoke_cli_skip_exits_successfully(tmp_path: Path) -> None:
    stdout = io.StringIO()
    code = run(
        ["--output-dir", str(tmp_path / "phase24f"), "--players", "2", "--max-rounds", "1"],
        stdout=stdout,
    )

    payload = json.loads(stdout.getvalue())
    assert code == 0
    assert payload["skipped"] is True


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
def test_forbidden_markers_absent_from_fake_server_manual_reports(
    tmp_path: Path,
    marker: str,
) -> None:
    result = _run_fake_server_manual_smoke(tmp_path)

    assert marker not in _artifact_text_without_allowed_boundary_fields(result)


def test_source_has_no_process_startup_code() -> None:
    source = Path(
        "scripts/run_provider_full_auto_real_provider_manual_smoke.py"
    ).read_text(encoding="utf-8")

    assert "subprocess" not in source.casefold()
    assert "start-process" not in source.casefold()


def test_source_has_no_db_service_review_approve_or_table_loop_imports() -> None:
    source = Path(
        "scripts/run_provider_full_auto_real_provider_manual_smoke.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "database",
        "sqlite",
        "sqlalchemy",
        "review_service",
        "approve",
        "table_loop",
        "provider_runtime",
        "fastapi",
    ):
        assert forbidden not in import_tokens


def _run_skip(
    tmp_path: Path,
    *,
    base_url: str | None = "http://127.0.0.1:65530/generate",
    players: int = 2,
    max_rounds: int = 1,
    acknowledgements: dict[str, bool] | None = None,
) -> dict[str, Any]:
    return run_manual_smoke(
        base_url=base_url,
        output_dir=tmp_path / "phase24f-skip",
        players=players,
        max_rounds=max_rounds,
        skip_screenshot=True,
        acknowledgements=acknowledgements if acknowledgements is not None else ACKS,
    )


def _run_fake_server_manual_smoke(tmp_path: Path) -> ManualSmokeResult:
    with _fake_provider_server(mode="normal") as server:
        payload = run_manual_smoke(
            base_url=server.url,
            output_dir=tmp_path / "phase24f-manual-test",
            players=2,
            max_rounds=1,
            skip_screenshot=True,
            test_http_server=True,
            acknowledgements=ACKS,
        )
    assert payload["ok"] is True, payload
    return ManualSmokeResult(payload)


def _artifact_text_without_allowed_boundary_fields(result: ManualSmokeResult) -> str:
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-run",
        "review_enqueued": "review-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "canonical_state_mutated": "canonical-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "raw_provider_body_persisted=false": "raw-provider-body-false-boundary",
        "fake_server_evidence_not_real_success": "fake-server-evidence-boundary",
        "fake-server evidence, not real provider success": "fake-server-evidence-boundary",
        "actual_http_transport": "actual-http-boundary-field",
        "test_http_server": "test-http-boundary-field",
    }
    sanitized = result.artifact_text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized
