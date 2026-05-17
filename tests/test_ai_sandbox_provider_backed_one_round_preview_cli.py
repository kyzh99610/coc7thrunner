from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli.ai_sandbox_provider_backed_one_round_preview import (
    run_ai_sandbox_provider_backed_one_round_preview,
)


REQUIRED_FLAGS = (
    "--mock-provider",
    "--one-round-only",
    "--sandbox-only-ack",
    "--non-authoritative-ack",
    "--provider-backed-shape-ack",
    "--raw-body-never-persisted-ack",
    "--no-real-provider",
    "--no-db-write",
    "--no-process-manager",
    "--no-retry",
    "--no-auto-approve",
    "--no-table-loop",
    "--no-review-enqueue",
)


def _args(
    output_dir: Path | str,
    *,
    scripted_stop: str = "none",
    omit: set[str] | None = None,
) -> list[str]:
    omitted = omit or set()
    args = [
        "--sample",
        "fog-hotel-provider-one-round",
        "--output-dir",
        str(output_dir),
        "--scripted-stop",
        scripted_stop,
    ]
    args.extend(flag for flag in REQUIRED_FLAGS if flag not in omitted)
    return args


def _run_cli(
    output_dir: Path | str,
    *,
    scripted_stop: str = "none",
    omit: set[str] | None = None,
) -> tuple[int, dict[str, Any], str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_provider_backed_one_round_preview(
        _args(output_dir, scripted_stop=scripted_stop, omit=omit),
        stdout=stdout,
        stderr=stderr,
    )
    stdout_text = stdout.getvalue()
    stderr_text = stderr.getvalue()
    payload = json.loads(stdout_text) if stdout_text else {}
    return exit_code, payload, stdout_text, stderr_text


def _read_json(output_dir: Path) -> dict[str, Any]:
    return json.loads((output_dir / "provider-one-round-run.json").read_text(encoding="utf-8"))


def _preview(output_dir: Path) -> str:
    return (output_dir / "provider-one-round-preview.md").read_text(encoding="utf-8")


def _summary(output_dir: Path) -> str:
    return (output_dir / "provider-one-round-run-summary.md").read_text(encoding="utf-8")


def _artifact_text(output_dir: Path) -> str:
    return "\n".join(
        (
            (output_dir / "provider-one-round-run.json").read_text(encoding="utf-8"),
            _preview(output_dir),
            _summary(output_dir),
        )
    )


def _normalized_for_marker_scan(text: str) -> str:
    return (
        text.replace('"table_loop_used": false', '"allowed-table-loop-used": false')
        .replace('"no_table_loop": true', '"no-table-loop": true')
        .replace("no_auto_approve", "no-auto-approve")
        .replace('"raw_provider_body_persisted": false', '"provider-body-persisted": false')
        .replace("raw provider body never persisted", "provider body never persisted")
    )


def test_cli_generates_artifacts_for_safe_mocked_provider_path(tmp_path: Path) -> None:
    exit_code, payload, _, _ = _run_cli(tmp_path)

    assert exit_code == 0
    assert payload["ok"] is True
    assert (tmp_path / "provider-one-round-run.json").is_file()
    assert (tmp_path / "provider-one-round-preview.md").is_file()
    assert (tmp_path / "provider-one-round-run-summary.md").is_file()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("provider_backed_shape", True),
        ("mocked_provider", True),
        ("real_provider_called", False),
        ("one_round_only", True),
        ("provider_called_count", 3),
        ("not_authoritative", True),
        ("canonical_state_mutated", False),
        ("requires_human_review_for_handoff", True),
        ("db_written", False),
        ("process_manager_used", False),
        ("retry_used", False),
        ("auto_approved", False),
        ("table_loop_used", False),
        ("review_enqueued", False),
        ("raw_provider_body_persisted", False),
    ),
)
def test_json_contains_required_boundary_fields(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)[field] == expected


@pytest.mark.parametrize(
    "phrase",
    (
        "Provider-backed one-round sandbox preview",
        "mocked provider outputs",
        "1 AI KP + 2 AI PL",
        "no DB write",
        "no real provider",
        "no process manager",
        "no retry",
        "no auto approve",
        "no table-loop",
    ),
)
def test_markdown_contains_required_boundary_phrases(
    tmp_path: Path,
    phrase: str,
) -> None:
    _run_cli(tmp_path)

    assert phrase in _preview(tmp_path)


def test_actor_call_order_is_keeper_then_two_investigators(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


@pytest.mark.parametrize(
    ("scripted_stop", "expected", "expected_count"),
    (
        ("kp_provider_error", "provider_error", 1),
        ("kp_timeout", "timeout", 1),
        ("kp_invalid_json", "invalid_json", 1),
        ("kp_safety_stop", "safety_stop", 1),
        ("pl1_safety_stop", "safety_stop", 2),
        ("pl2_safety_stop", "safety_stop", 3),
    ),
)
def test_scripted_stop_paths_write_safe_artifacts(
    tmp_path: Path,
    scripted_stop: str,
    expected: str,
    expected_count: int,
) -> None:
    exit_code, _, _, _ = _run_cli(tmp_path, scripted_stop=scripted_stop)
    payload = _read_json(tmp_path)

    assert exit_code == 0
    assert payload["stop_reason"] == expected
    assert payload["provider_called_count"] == expected_count


@pytest.mark.parametrize(
    "missing_flag",
    (
        "--mock-provider",
        "--one-round-only",
        "--provider-backed-shape-ack",
        "--raw-body-never-persisted-ack",
        "--no-real-provider",
        "--no-db-write",
        "--no-process-manager",
        "--no-retry",
        "--no-auto-approve",
        "--no-table-loop",
        "--no-review-enqueue",
    ),
)
def test_rejects_missing_required_flags(
    tmp_path: Path,
    missing_flag: str,
) -> None:
    exit_code, _, _, stderr = _run_cli(tmp_path, omit={missing_flag})

    assert exit_code == 2
    assert json.loads(stderr)["ok"] is False


def test_rejects_output_traversal() -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_provider_backed_one_round_preview(
        _args("build-artifacts/../escape"),
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert json.loads(stderr.getvalue())["code"] == "unsafe_output_dir"


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "data/coc_runner.db",
        "production AI enabled",
        "autonomous canonical",
    ),
)
def test_artifacts_exclude_forbidden_markers(tmp_path: Path, marker: str) -> None:
    _run_cli(tmp_path)

    assert marker.lower() not in _normalized_for_marker_scan(_artifact_text(tmp_path)).lower()


def test_artifacts_exclude_table_loop_marker_except_allowed_boundary_labels(
    tmp_path: Path,
) -> None:
    _run_cli(tmp_path)

    assert "table_loop" not in _normalized_for_marker_scan(_artifact_text(tmp_path)).lower()


def test_artifacts_exclude_raw_provider_body_marker_except_allowed_boundary_labels(
    tmp_path: Path,
) -> None:
    _run_cli(tmp_path)

    assert "raw provider body" not in _normalized_for_marker_scan(_artifact_text(tmp_path)).lower()


def test_cli_source_has_no_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_provider_backed_one_round_preview.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    forbidden_import_fragments = (
        "SessionService",
        "repository",
        "review_service",
        "approve",
        "table_loop",
        "api.",
        "fastapi",
        "electron",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
        "local_provider",
    )
    lowered = import_lines.casefold()
    for marker in forbidden_import_fragments:
        assert marker.casefold() not in lowered
