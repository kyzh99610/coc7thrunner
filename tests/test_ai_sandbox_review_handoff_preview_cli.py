from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli.ai_sandbox_review_handoff_preview import (
    run_ai_sandbox_review_handoff_preview,
)


REQUIRED_FLAGS = (
    "--sandbox-only-ack",
    "--non-authoritative-ack",
    "--review-ready-artifact-only",
    "--no-review-enqueue",
    "--no-draft-action",
    "--no-reviewed-action",
    "--no-authoritative-action",
    "--no-db-write",
    "--no-auto-approve",
    "--no-table-loop",
)


def test_cli_generates_json_markdown_summary_artifacts(tmp_path: Path) -> None:
    exit_code, payload, _, _ = _run_cli(tmp_path)

    assert exit_code == 0
    assert payload["ok"] is True
    assert (tmp_path / "review-handoff-package.json").exists()
    assert (tmp_path / "review-handoff-preview.md").exists()
    assert (tmp_path / "review-handoff-run-summary.md").exists()


def test_json_includes_ready_for_review_true(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["ready_for_review"] is True


def test_json_includes_review_ready_artifact_only_true(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["review_ready_artifact_only"] is True


def test_json_includes_requires_human_review_true(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["requires_human_review"] is True


def test_json_includes_creates_draft_action_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["creates_draft_action"] is False


def test_json_includes_creates_reviewed_action_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["creates_reviewed_action"] is False


def test_json_includes_creates_authoritative_action_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["creates_authoritative_action"] is False


def test_json_includes_review_enqueued_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["review_enqueued"] is False


def test_json_includes_canonical_state_mutated_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["canonical_state_mutated"] is False


def test_json_includes_db_written_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["db_written"] is False


def test_json_includes_auto_approved_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["auto_approved"] is False


def test_json_includes_table_loop_used_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["table_loop_used"] is False


def test_json_includes_behavior_memory_updated_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["behavior_memory_updated"] is False


def test_json_includes_not_authoritative_true(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    assert _read_json(tmp_path)["not_authoritative"] is True


@pytest.mark.parametrize(
    "text",
    (
        "AI Sandbox Review Handoff Preview",
        "review-ready artifact only",
        "not a DraftAction",
        "not a ReviewedAction",
        "not authoritative",
        "no review enqueue",
        "no DB write",
        "no auto approve",
        "no table-loop",
        "requires human review",
    ),
)
def test_markdown_includes_required_boundary_text(tmp_path: Path, text: str) -> None:
    _run_cli(tmp_path)
    assert text in _preview(tmp_path)


@pytest.mark.parametrize(
    "missing_flag",
    (
        "--sandbox-only-ack",
        "--non-authoritative-ack",
        "--review-ready-artifact-only",
        "--no-review-enqueue",
        "--no-draft-action",
        "--no-reviewed-action",
        "--no-authoritative-action",
        "--no-db-write",
        "--no-auto-approve",
        "--no-table-loop",
    ),
)
def test_rejects_missing_required_ack(tmp_path: Path, missing_flag: str) -> None:
    exit_code, payload, _, stderr_text = _run_cli(tmp_path, omit={missing_flag})

    assert exit_code == 2
    error_payload = json.loads(stderr_text)
    assert error_payload["error"]["code"] == "missing_required_ack"
    assert missing_flag.removeprefix("--") in error_payload["error"]["message"]
    assert payload == {}


def test_rejects_output_traversal(tmp_path: Path) -> None:
    exit_code, _, _, stderr_text = _run_cli(tmp_path / ".." / "escape")

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] == "invalid_output_dir"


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
    ),
)
def test_artifacts_exclude_forbidden_markers(tmp_path: Path, marker: str) -> None:
    _run_cli(tmp_path)

    assert marker.casefold() not in _normalized_artifact_text(tmp_path).casefold()


def test_cli_source_has_no_runtime_service_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_review_handoff_preview.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line
        for line in source.splitlines()
        if line.startswith("import ") or line.startswith("from ")
    ).casefold()
    import_lines = import_lines.replace("ai_sandbox_review_handoff_builder", "")
    import_lines = import_lines.replace("ai_sandbox_review_handoff_contract", "")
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


def test_candidate_counts_and_source_refs_are_deterministic(tmp_path: Path) -> None:
    _run_cli(tmp_path)
    payload = _read_json(tmp_path)

    assert payload["candidate_count"] == 11
    assert payload["timeline_candidate_count"] == 3
    assert payload["consequence_candidate_count"] == 2
    assert payload["artifact_ref_count"] == 4
    assert payload["replay_ref_count"] == 2
    assert payload["source_replay_package_id"] == "replay-package-fog-hotel-handoff"
    assert payload["source_export_package_id"] == "export-package-fog-hotel-handoff"


def _args(output_dir: Path | str, *, omit: set[str] | None = None) -> list[str]:
    omitted = omit or set()
    args = [
        "--sample",
        "fog-hotel-handoff",
        "--output-dir",
        str(output_dir),
    ]
    args.extend(flag for flag in REQUIRED_FLAGS if flag not in omitted)
    return args


def _run_cli(
    output_dir: Path | str,
    *,
    omit: set[str] | None = None,
) -> tuple[int, dict[str, Any], str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_review_handoff_preview(
        _args(output_dir, omit=omit),
        stdout=stdout,
        stderr=stderr,
    )
    stdout_text = stdout.getvalue()
    stderr_text = stderr.getvalue()
    payload = json.loads(stdout_text) if stdout_text else {}
    return exit_code, payload, stdout_text, stderr_text


def _read_json(output_dir: Path) -> dict[str, Any]:
    return json.loads(
        (output_dir / "review-handoff-package.json").read_text(encoding="utf-8")
    )


def _preview(output_dir: Path) -> str:
    return (output_dir / "review-handoff-preview.md").read_text(encoding="utf-8")


def _summary(output_dir: Path) -> str:
    return (output_dir / "review-handoff-run-summary.md").read_text(encoding="utf-8")


def _artifact_text(output_dir: Path) -> str:
    return "\n".join(
        (
            (output_dir / "review-handoff-package.json").read_text(encoding="utf-8"),
            _preview(output_dir),
            _summary(output_dir),
        )
    )


def _normalized_artifact_text(output_dir: Path) -> str:
    text = _artifact_text(output_dir)
    replacements = {
        '"creates_draft_action": false': '"creates-draft-action": false',
        '"creates_reviewed_action": false': '"creates-reviewed-action": false',
        '"creates_authoritative_action": false': '"creates-authoritative-action": false',
        '"review_enqueued": false': '"review-enqueued": false',
        '"table_loop_used": false': '"table-loop-used": false',
        "not a DraftAction": "not a draft action",
        "not a ReviewedAction": "not a reviewed action",
        "no table-loop": "no table loop",
    }
    for source, replacement in replacements.items():
        text = text.replace(source, replacement)
    return text
