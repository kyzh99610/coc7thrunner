from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli.ai_sandbox_provider_full_auto_preview import (
    run_ai_sandbox_provider_full_auto_preview,
)
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
)


REQUIRED_FLAGS = (
    "--mock-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)


def test_cli_runs_one_kp_two_pl_for_two_rounds(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=2, max_rounds=2)

    assert result.code == 0
    assert result.run_json["players"] == 2
    assert result.run_json["provider_call_count"] == 6
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_cli_runs_one_kp_four_pl_for_one_round(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=4, max_rounds=1)

    assert result.code == 0
    assert result.run_json["provider_call_count"] == 5
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
        "investigator-4",
    ]


def test_rejects_players_less_than_two(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=1)

    assert result.code == 2
    assert "--players" in result.stderr


def test_rejects_players_more_than_four(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=5)

    assert result.code == 2
    assert "--players" in result.stderr


def test_rejects_max_rounds_zero(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, max_rounds=0)

    assert result.code == 2
    assert "--max-rounds" in result.stderr


def test_rejects_missing_mock_provider(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, omit=("--mock-provider",))

    assert result.code == 2
    assert "--mock-provider" in result.stderr


@pytest.mark.parametrize(
    "extra",
    (
        ("--real-provider",),
        ("--real-provider-base-url", "http://127.0.0.1:11434"),
        ("--provider-base-url", "http://127.0.0.1:11434"),
    ),
)
def test_rejects_real_provider_or_base_url_flags(
    tmp_path: Path,
    extra: tuple[str, ...],
) -> None:
    result = _run_preview(tmp_path, extra=extra)

    assert result.code == 2
    assert "provider" in result.stderr


@pytest.mark.parametrize(
    "flag",
    (
        "--sandbox-only-ack",
        "--artifact-only-ack",
        "--non-authoritative-ack",
        "--no-db-write",
        "--no-real-provider",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ),
)
def test_rejects_missing_required_ack(tmp_path: Path, flag: str) -> None:
    result = _run_preview(tmp_path, omit=(flag,))

    assert result.code == 2
    assert flag in result.stderr


def test_writes_json_artifact(tmp_path: Path) -> None:
    result = _run_preview(tmp_path)

    assert result.json_path.exists()


def test_writes_markdown_preview(tmp_path: Path) -> None:
    result = _run_preview(tmp_path)

    assert result.preview_path.exists()


def test_writes_summary_artifact(tmp_path: Path) -> None:
    result = _run_preview(tmp_path)

    assert result.summary_path.exists()


def test_json_contains_mock_provider_true(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["mock_provider"] is True


def test_json_contains_real_provider_touched_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["real_provider_touched"] is False


def test_json_contains_raw_provider_body_persisted_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["raw_provider_body_persisted"] is False


def test_json_contains_canonical_state_mutated_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["canonical_state_mutated"] is False


def test_json_contains_db_written_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["db_written"] is False


def test_json_contains_review_enqueued_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["review_enqueued"] is False


def test_json_contains_table_loop_used_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["table_loop_used"] is False


def test_json_contains_behavior_memory_updated_false(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["behavior_memory_updated"] is False


def test_markdown_contains_sandbox_only(tmp_path: Path) -> None:
    assert "Sandbox only" in _run_preview(tmp_path).preview_markdown


def test_markdown_contains_no_real_provider(tmp_path: Path) -> None:
    assert "No real provider" in _run_preview(tmp_path).preview_markdown


def test_markdown_contains_no_canonical_mutation(tmp_path: Path) -> None:
    assert "No canonical mutation" in _run_preview(tmp_path).preview_markdown


def test_markdown_contains_round_by_round_timeline(tmp_path: Path) -> None:
    assert "Round-by-round timeline" in _run_preview(tmp_path).preview_markdown


def test_provider_call_count_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["provider_call_count"]
    second = _run_preview(tmp_path / "second").run_json["provider_call_count"]

    assert first == second == 6


def test_actor_order_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["actor_order"]
    second = _run_preview(tmp_path / "second").run_json["actor_order"]

    assert first == second == ["keeper", "investigator-1", "investigator-2"]


def test_no_retry(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["retry_count"] == 0


def test_stop_reason_max_rounds_reached_in_normal_run(tmp_path: Path) -> None:
    assert (
        _run_preview(tmp_path).run_json["stop_reason"]
        == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED.value
    )


def test_can_script_provider_safety_stop(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-stop", "safety_stop"))

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value


def test_can_script_dice_required(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-stop", "dice_required"))

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.DICE_REQUIRED.value


def test_can_script_combat_or_san_required(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-stop", "combat_or_san_required"))

    assert (
        result.run_json["stop_reason"]
        == AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED.value
    )


def test_unsafe_marker_is_rejected_with_safe_failure_artifact(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-unsafe-marker", "raw_context"))

    assert result.code == 0
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert "raw_context" not in _artifact_text_without_allowed_boundary_fields(result)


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
def test_forbidden_markers_not_in_artifacts(tmp_path: Path, marker: str) -> None:
    result = _run_preview(tmp_path)

    assert marker not in _artifact_text_without_allowed_boundary_fields(result)


def test_output_traversal_rejected(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, output_dir=Path("..") / "unsafe")

    assert result.code == 2
    assert "traversal" in result.stderr


def test_data_coc_runner_db_output_rejected(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, output_dir=tmp_path / "data" / "coc_runner.db")

    assert result.code == 2
    assert "Production DB path" in result.stderr


def test_source_has_no_real_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_provider_full_auto_preview.py"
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


class CliRunResult:
    def __init__(
        self,
        *,
        code: int,
        stdout: str,
        stderr: str,
        output_dir: Path,
    ) -> None:
        self.code = code
        self.stdout = stdout
        self.stderr = stderr
        self.output_dir = output_dir
        self.stdout_json = json.loads(stdout) if stdout.strip() else {}
        self.json_path = Path(self.stdout_json.get("json_path", output_dir / "provider-full-auto-run.json"))
        self.preview_path = Path(self.stdout_json.get("preview_path", output_dir / "provider-full-auto-preview.md"))
        self.summary_path = Path(self.stdout_json.get("summary_path", output_dir / "provider-full-auto-run-summary.md"))
        self.run_json = (
            json.loads(self.json_path.read_text(encoding="utf-8"))
            if self.json_path.exists()
            else {}
        )
        self.preview_markdown = (
            self.preview_path.read_text(encoding="utf-8")
            if self.preview_path.exists()
            else ""
        )
        self.summary_markdown = (
            self.summary_path.read_text(encoding="utf-8")
            if self.summary_path.exists()
            else ""
        )


def _run_preview(
    tmp_path: Path,
    *,
    players: int = 2,
    max_rounds: int = 2,
    omit: tuple[str, ...] = (),
    extra: tuple[str, ...] = (),
    output_dir: Path | None = None,
) -> CliRunResult:
    actual_output_dir = output_dir or tmp_path / "preview-output"
    args = [
        "--sample",
        "fog-hotel-provider-full-auto",
        "--players",
        str(players),
        "--max-rounds",
        str(max_rounds),
        "--output-dir",
        str(actual_output_dir),
        *REQUIRED_FLAGS,
        *extra,
    ]
    filtered_args = [arg for arg in args if arg not in set(omit)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_provider_full_auto_preview(
        filtered_args,
        stdout=stdout,
        stderr=stderr,
    )
    return CliRunResult(
        code=code,
        stdout=stdout.getvalue(),
        stderr=stderr.getvalue(),
        output_dir=actual_output_dir,
    )


def _artifact_text_without_allowed_boundary_fields(result: CliRunResult) -> str:
    text = "\n".join(
        (
            json.dumps(result.run_json, ensure_ascii=False, sort_keys=True),
            result.preview_markdown,
            result.summary_markdown,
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
    }
    sanitized = text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized
