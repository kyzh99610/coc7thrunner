from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)


REQUIRED_FLAGS = (
    "--mock-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--generated-scenario-ack",
    "--generated-party-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)


def test_cli_generates_scenario_party_and_run_for_two_players_two_rounds(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=2, max_rounds=2)

    assert result.code == 0
    assert result.run_json["players"] == 2
    assert result.run_json["generation_provider_call_count"] == 2
    assert result.run_json["run_provider_call_count"] == 6
    assert result.run_json["total_provider_call_count"] == 8
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_cli_generates_scenario_party_and_run_for_four_players_one_round(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=4, max_rounds=1)

    assert result.code == 0
    assert result.run_json["players"] == 4
    assert result.run_json["run_provider_call_count"] == 5
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
        "investigator-4",
    ]


@pytest.mark.parametrize(
    ("players", "expected"),
    (
        (1, "--players"),
        (5, "--players"),
    ),
)
def test_rejects_invalid_player_count(tmp_path: Path, players: int, expected: str) -> None:
    result = _run_preview(tmp_path, players=players)

    assert result.code == 2
    assert expected in result.stderr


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
        ("--base-url", "http://127.0.0.1:11500/generate"),
        ("--real-provider-base-url", "http://127.0.0.1:11500/generate"),
        ("--provider-base-url", "http://127.0.0.1:11500/generate"),
    ),
)
def test_rejects_real_provider_or_base_url_flags(
    tmp_path: Path,
    extra: tuple[str, ...],
) -> None:
    result = _run_preview(tmp_path, extra=extra)

    assert result.code == 2
    assert "Real-provider" in result.stderr


@pytest.mark.parametrize(
    "flag",
    (
        "--sandbox-only-ack",
        "--artifact-only-ack",
        "--generated-scenario-ack",
        "--generated-party-ack",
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
    assert _run_preview(tmp_path).json_path.exists()


def test_writes_markdown_preview(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).preview_path.exists()


def test_writes_summary_artifact(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).summary_path.exists()


def test_json_contains_scenario_artifact_ref(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["scenario_artifact_ref"]


def test_json_contains_party_artifact_ref(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["party_artifact_ref"]


def test_json_contains_actor_order(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["actor_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("mock_provider", True),
        ("real_provider_touched", False),
        ("raw_provider_body_persisted", False),
        ("canonical_state_mutated", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_json_boundary_fields(tmp_path: Path, field: str, expected: object) -> None:
    assert _run_preview(tmp_path).run_json[field] == expected


@pytest.mark.parametrize(
    "required_text",
    (
        "Generated scenario",
        "AI KP + AI PL roster",
        "Round-by-round timeline",
        "No real provider",
        "No canonical mutation",
        "Mock provider only",
        "Requires human review for handoff",
    ),
)
def test_markdown_contains_required_text(tmp_path: Path, required_text: str) -> None:
    assert required_text in _run_preview(tmp_path).preview_markdown


def test_generation_provider_call_count_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["generation_provider_call_count"]
    second = _run_preview(tmp_path / "second").run_json["generation_provider_call_count"]

    assert first == second == 2


def test_run_provider_call_count_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["run_provider_call_count"]
    second = _run_preview(tmp_path / "second").run_json["run_provider_call_count"]

    assert first == second == 6


def test_actor_order_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["actor_order"]
    second = _run_preview(tmp_path / "second").run_json["actor_order"]

    assert first == second == ["keeper", "investigator-1", "investigator-2"]


def test_no_retry(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["retry_count"] == 0


def test_normal_run_stop_reason_max_rounds_reached(tmp_path: Path) -> None:
    assert (
        _run_preview(tmp_path).run_json["stop_reason"]
        == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED.value
    )


def test_can_script_scenario_provider_error_fail_closed(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-scenario-stop", "provider_error"))

    assert result.code == 0
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.PROVIDER_ERROR.value
    assert result.run_json["generation_provider_call_count"] == 1
    assert result.run_json["run_provider_call_count"] == 0


def test_can_script_party_provider_error_fail_closed(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-party-stop", "provider_error"))

    assert result.code == 0
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.PROVIDER_ERROR.value
    assert result.run_json["generation_provider_call_count"] == 2
    assert result.run_json["run_provider_call_count"] == 0


def test_can_script_loop_safety_stop_fail_closed(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-loop-stop", "safety_stop"))

    assert result.code == 0
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert result.run_json["run_provider_call_count"] == 1


def test_can_script_dice_required(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-loop-stop", "dice_required"))

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.DICE_REQUIRED.value


def test_unsafe_marker_rejected_with_safe_failure_artifact(tmp_path: Path) -> None:
    result = _run_preview(
        tmp_path,
        extra=(
            "--script-loop-stop",
            "safety_stop",
            "--script-unsafe-marker",
            "raw_context",
        ),
    )

    assert result.code == 0
    assert result.json_path.exists()
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert "raw_context" not in _artifact_text_without_allowed_boundary_fields(result)


def test_public_preview_does_not_expose_kp_only_truth_body(tmp_path: Path) -> None:
    text = _artifact_text_without_allowed_boundary_fields(_run_preview(tmp_path))

    assert "raw_kp_truth" not in text
    assert "kp-only truth body" not in text


def test_public_preview_does_not_expose_player_private_profiles(tmp_path: Path) -> None:
    text = _artifact_text_without_allowed_boundary_fields(_run_preview(tmp_path))

    assert "private_background_fingerprint" not in text
    assert "party_private_summary_fingerprint" not in text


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
        "src/coc_runner/cli/ai_sandbox_generated_provider_full_auto_preview.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "actual_http_transport",
        "local_llm_service",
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
        self.json_path = Path(
            self.stdout_json.get(
                "json_path",
                output_dir / "generated-provider-full-auto-run.json",
            )
        )
        self.preview_path = Path(
            self.stdout_json.get(
                "preview_path",
                output_dir / "generated-provider-full-auto-preview.md",
            )
        )
        self.summary_path = Path(
            self.stdout_json.get(
                "summary_path",
                output_dir / "generated-provider-full-auto-run-summary.md",
            )
        )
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
    actual_output_dir = output_dir or tmp_path / "generated-preview-output"
    args = [
        "--sample",
        "generated-fog-hotel-full-auto",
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
    code = run_ai_sandbox_generated_provider_full_auto_preview(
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
        "raw_body_never_persisted": "raw-body-boundary-field",
        "not_authoritative": "not-authoritative-boundary-field",
    }
    sanitized = text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized
