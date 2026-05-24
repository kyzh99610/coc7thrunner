from __future__ import annotations

import io
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_artifact_discovery_fixtures import (
    build_sample_discovery_result,
)
from coc_runner.cli import ai_sandbox_discovery_internal_shell_static_mock as discovery_mock
from coc_runner.cli.ai_sandbox_discovery_internal_shell_static_mock import (
    run_ai_sandbox_discovery_internal_shell_static_mock,
)


def test_cli_renders_discovery_derived_static_html_mock(tmp_path: Path) -> None:
    exit_code, _, _ = _run_cli(tmp_path)

    assert exit_code == 0
    assert _output_path(tmp_path).exists()


@pytest.mark.parametrize(
    "text",
    (
        "AI Sandbox",
        "Discovery-derived internal shell mock",
        "Sandbox only",
        "Artifacts only",
        "Discovery only",
        "Not authoritative",
        "No canonical mutation",
        "No filesystem scan",
        "No DB read",
        "No DB write",
        "No provider required",
        "No review enqueue",
        "No behavior memory update",
        "Requires human review",
        "Artifact Browser",
        "Run Launcher Placeholder",
        "Run History / Replay Placeholder",
        "Observer Report Viewer Placeholder",
        "Review Handoff Viewer Placeholder",
        "Diagnostics / Safety Scan Panel",
        "Disabled until explicit preflight",
        "not DraftAction",
        "not ReviewedAction",
        "discovery_only=true",
        "not_source_of_truth=true",
        "no_files_read=true",
        "no_db_read=true",
        "no_provider_call=true",
    ),
)
def test_html_contains_required_discovery_static_mock_text(tmp_path: Path, text: str) -> None:
    _run_cli(tmp_path)

    assert text in _html(tmp_path)


def test_html_includes_discovery_result_fingerprint(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert build_sample_discovery_result().result_fingerprint in _html(tmp_path)


def test_html_includes_adapter_fingerprint(tmp_path: Path) -> None:
    _, stdout_text, _ = _run_cli(tmp_path)
    payload = json.loads(stdout_text)

    assert payload["adapter_fingerprint"] in _html(tmp_path)


def test_html_includes_source_mode_groups(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    html = _html(tmp_path)
    for source_mode in (
        "fake_full_auto",
        "review_handoff_preview",
        "replay_export_package",
        "visual_smoke_report",
        "manual_provider_smoke_skipped",
    ):
        assert source_mode in html


def test_html_includes_artifact_rows(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    html = _html(tmp_path)
    assert "candidate-fake-full-auto-run-json" in html
    assert "candidate-review-handoff-package" in html


def test_html_escapes_script_from_discovery_candidate_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = build_sample_discovery_result()
    changed_candidate = replace(
        result.candidates[0],
        relative_path_label="phase22d/<script>alert(1)</script>.json",
        path_fingerprint="fp-path-script-safe",
    )
    changed = replace(result, candidates=(changed_candidate, *result.candidates[1:]))
    monkeypatch.setattr(discovery_mock, "build_sample_discovery_result", lambda: changed)

    exit_code, _, _ = _run_cli(tmp_path)

    assert exit_code == 0
    html = _html(tmp_path)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;.json" in html
    assert "<script>alert(1)</script>.json" not in html


def test_html_escapes_img_from_discovery_candidate_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = build_sample_discovery_result()
    changed_candidate = replace(
        result.candidates[0],
        relative_path_label='phase22d/<img src="x">.json',
        path_fingerprint="fp-path-img-safe",
    )
    changed = replace(result, candidates=(changed_candidate, *result.candidates[1:]))
    monkeypatch.setattr(discovery_mock, "build_sample_discovery_result", lambda: changed)

    exit_code, _, _ = _run_cli(tmp_path)

    assert exit_code == 0
    html = _html(tmp_path)
    assert "&lt;img src=&quot;x&quot;&gt;.json" in html
    assert '<img src="x">.json' not in html


@pytest.mark.parametrize(
    "flag",
    (
        "--discovery-only-ack",
        "--no-filesystem-scan",
        "--no-db-read",
        "--no-db-write",
        "--no-provider",
        "--no-review-enqueue",
        "--no-canonical-mutation",
    ),
)
def test_rejects_missing_required_ack(tmp_path: Path, flag: str) -> None:
    exit_code, _, stderr_text = _run_cli(tmp_path, omit=flag)

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] == (
        "discovery_internal_shell_static_mock_missing_ack"
    )


def test_rejects_output_traversal(tmp_path: Path) -> None:
    exit_code, _, stderr_text = _run_cli(tmp_path, output=tmp_path / ".." / "mock.html")

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] == (
        "discovery_internal_shell_static_mock_invalid_output"
    )


def test_rejects_data_coc_runner_db_output(tmp_path: Path) -> None:
    exit_code, _, stderr_text = _run_cli(tmp_path, output=tmp_path / "data" / "coc_runner.db")

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] == (
        "discovery_internal_shell_static_mock_invalid_output"
    )


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
        "production UI route enabled",
        "real provider started",
        "review was enqueued",
        "canonical state updated",
        "behavior memory updated",
        "filesystem scan completed",
        "artifact runtime loaded",
        "DB read completed",
    ),
)
def test_rejects_forbidden_or_misleading_payload_text(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    marker: str,
) -> None:
    result = replace(build_sample_discovery_result(), safe_metadata={"unsafe": marker})
    monkeypatch.setattr(discovery_mock, "build_sample_discovery_result", lambda: result)

    exit_code, _, stderr_text = _run_cli(tmp_path)

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] in {
        "discovery_internal_shell_static_mock_adapter_invalid",
        "discovery_internal_shell_static_mock_payload_unsafe",
    }


def test_source_has_no_artifact_read_or_scan_calls() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_discovery_internal_shell_static_mock.py"
    ).read_text(encoding="utf-8")

    for forbidden in ("open(", ".read", ".glob", "os.listdir", ".iterdir"):
        assert forbidden not in source


def test_source_has_no_runtime_service_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_discovery_internal_shell_static_mock.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line
        for line in source.splitlines()
        if line.startswith("import ") or line.startswith("from ")
    ).casefold()
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines))

    for forbidden in (
        "provider",
        "shim",
        "model",
        "api",
        "table_loop",
        "db",
        "database",
        "review",
        "approve",
    ):
        assert forbidden not in import_tokens


def _run_cli(
    tmp_path: Path,
    *,
    omit: str | None = None,
    output: Path | None = None,
) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    args = [
        "--sample",
        "discovery-browser",
        "--output",
        str(output or _output_path(tmp_path)),
        "--sandbox-only-ack",
        "--artifact-only-ack",
        "--discovery-only-ack",
        "--non-authoritative-ack",
        "--no-filesystem-scan",
        "--no-db-read",
        "--no-db-write",
        "--no-provider",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ]
    if omit is not None:
        args.remove(omit)
    exit_code = run_ai_sandbox_discovery_internal_shell_static_mock(
        args,
        stdout=stdout,
        stderr=stderr,
    )
    return exit_code, stdout.getvalue(), stderr.getvalue()


def _output_path(tmp_path: Path) -> Path:
    return tmp_path / "ai-sandbox-discovery-internal-shell-mock.html"


def _html(tmp_path: Path) -> str:
    return _output_path(tmp_path).read_text(encoding="utf-8")
