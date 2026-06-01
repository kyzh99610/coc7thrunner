import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher import (
    run_ai_sandbox_generated_full_auto_m0_launcher,
)


FLAGS = (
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
    "--skip-screenshot",
)

EXPECTED_BUNDLE_ARTIFACTS = (
    "generated-provider-full-auto-run.json",
    "generated-provider-full-auto-preview.md",
    "generated-provider-full-auto-run-summary.md",
    "generated-provider-full-auto-report.html",
    "generated-full-auto-m0-demo-index.html",
    "generated-full-auto-m0-demo-manifest.json",
    "generated-provider-full-auto-report-1280x720.json",
    "generated-provider-full-auto-report-visual-smoke.md",
    "generated-full-auto-replay-viewer.html",
    "generated-full-auto-replay-viewer.md",
    "generated-full-auto-replay-viewer-smoke.json",
    "generated-full-auto-replay-viewer-smoke.md",
)


class LauncherResult:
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
        self.status_json_path = Path(
            self.stdout_json.get(
                "status_json_path",
                output_dir / "generated-full-auto-m0-launcher-status.json",
            )
        )
        self.status_md_path = Path(
            self.stdout_json.get(
                "status_markdown_path",
                output_dir / "generated-full-auto-m0-launcher-status.md",
            )
        )
        self.status = (
            json.loads(self.status_json_path.read_text(encoding="utf-8"))
            if self.status_json_path.exists()
            else {}
        )
        self.status_markdown = (
            self.status_md_path.read_text(encoding="utf-8")
            if self.status_md_path.exists()
            else ""
        )


def test_launcher_runs_and_writes_status_json(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path)

    assert result.code == 0
    assert result.status_json_path.exists()


def test_launcher_writes_status_markdown(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path)

    assert result.code == 0
    assert result.status_md_path.exists()


@pytest.mark.parametrize("artifact_name", EXPECTED_BUNDLE_ARTIFACTS)
def test_launcher_builds_expected_bundle_artifacts(
    tmp_path: Path,
    artifact_name: str,
) -> None:
    result = _run_launcher(tmp_path)

    assert (result.output_dir / artifact_name).exists()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("mock_provider", True),
        ("generated_scenario", True),
        ("generated_party", True),
        ("run_completed", True),
        ("visual_smoke_success", True),
        ("replay_viewer_generated", True),
        ("replay_viewer_visual_smoke_success", True),
        ("rule_cues_present", True),
        ("clue_progression_present", True),
        ("real_provider_touched", False),
        ("raw_provider_body_persisted", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_status_boundary_fields(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    assert _run_launcher(tmp_path).status[field] == expected


def test_status_contains_artifact_paths_and_count(tmp_path: Path) -> None:
    status = _run_launcher(tmp_path).status

    assert status["artifact_count"] == len(status["artifact_paths"])
    assert any(path.endswith("generated-full-auto-m0-demo-index.html") for path in status["artifact_paths"])
    assert any(path.endswith("generated-full-auto-replay-viewer.html") for path in status["artifact_paths"])
    assert any(path.endswith("generated-full-auto-m0-launcher-status.json") for path in status["artifact_paths"])


def test_status_contains_replay_viewer_paths_and_fingerprints(tmp_path: Path) -> None:
    status = _run_launcher(tmp_path).status

    assert any(
        path.endswith("generated-full-auto-replay-viewer.html")
        for path in status["replay_viewer_artifact_paths"]
    )
    assert set(status["replay_viewer_artifact_fingerprints"]) >= {
        "REPLAY_VIEWER_HTML",
        "REPLAY_VIEWER_MD",
        "REPLAY_VIEWER_VISUAL_SMOKE_JSON",
        "REPLAY_VIEWER_VISUAL_SMOKE_MD",
    }


def test_status_contains_cyber_cricket_telemetry(tmp_path: Path) -> None:
    telemetry = _run_launcher(tmp_path).status["cyber_cricket_telemetry"]

    assert telemetry["viewer_readiness_score"] == 100
    assert telemetry["run_quality_label"] == "demo-ready"


@pytest.mark.parametrize(
    "field",
    ("run_fingerprint", "generation_fingerprint", "integrated_fingerprint"),
)
def test_status_contains_fingerprints(tmp_path: Path, field: str) -> None:
    value = _run_launcher(tmp_path).status[field]

    assert isinstance(value, str)
    assert value


@pytest.mark.parametrize(
    "required_text",
    (
        "Generated Full-Auto M0 Launcher",
        "Cyber-cricket preview",
        "Generated scenario",
        "Generated party",
        "AI KP + AI PL multi-round run",
        "HTML report",
        "Visual smoke",
        "Replay / Observer Viewer",
        "CoC rule cue summary",
        "Clue progression",
        "viewer_readiness_score",
        "run_quality_label",
        "塞博斗蛐蛐可看性指标",
        "Index path",
        "Manifest path",
        "Safety boundary",
        "No real provider",
        "No canonical mutation",
    ),
)
def test_status_markdown_contains_required_text(
    tmp_path: Path,
    required_text: str,
) -> None:
    assert required_text in _run_launcher(tmp_path).status_markdown


def test_rejects_missing_mock_provider(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path, omit=("--mock-provider",))

    assert result.code == 2
    assert "--mock-provider" in result.stderr


@pytest.mark.parametrize(
    "extra",
    (
        ("--real-provider",),
        ("--base-url", "http://127.0.0.1:11500/generate"),
    ),
)
def test_rejects_real_provider_or_base_url(
    tmp_path: Path,
    extra: tuple[str, ...],
) -> None:
    result = _run_launcher(tmp_path, extra=extra)

    assert result.code == 2
    assert "provider" in result.stderr


@pytest.mark.parametrize(
    "flag",
    (
        "--sandbox-only-ack",
        "--generated-scenario-ack",
        "--generated-party-ack",
        "--no-db-write",
        "--no-real-provider",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ),
)
def test_rejects_missing_required_ack(tmp_path: Path, flag: str) -> None:
    result = _run_launcher(tmp_path, omit=(flag,))

    assert result.code == 2
    assert flag in result.stderr


@pytest.mark.parametrize(
    ("players", "expected"),
    ((1, "--players"), (5, "--players")),
)
def test_rejects_players_outside_range(
    tmp_path: Path,
    players: int,
    expected: str,
) -> None:
    result = _run_launcher(tmp_path, players=players)

    assert result.code == 2
    assert expected in result.stderr


def test_rejects_max_rounds_zero(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path, max_rounds=0)

    assert result.code == 2
    assert "--max-rounds" in result.stderr


def test_rejects_output_traversal(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path, output_dir=Path("..") / "unsafe")

    assert result.code == 2
    assert "traversal" in result.stderr


def test_rejects_data_coc_runner_db_output(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path, output_dir=tmp_path / "data" / "coc_runner.db")

    assert result.code == 2
    assert "Production DB path" in result.stderr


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
def test_forbidden_markers_absent_from_launcher_artifacts(
    tmp_path: Path,
    marker: str,
) -> None:
    result = _run_launcher(tmp_path)

    assert marker not in _launcher_artifact_text_without_allowed_boundaries(result)


def test_source_has_no_subprocess_popen_or_process_manager_usage() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_generated_full_auto_m0_launcher.py"
    ).read_text(encoding="utf-8")

    assert "subprocess" not in source.casefold()
    assert "popen" not in source.casefold()
    assert "start-process" not in source.casefold()


def test_source_has_no_real_provider_or_model_startup_code() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_generated_full_auto_m0_launcher.py"
    ).read_text(encoding="utf-8")

    assert "ollama" not in source.casefold()
    assert "llama.cpp" not in source.casefold()
    assert "model_process" not in source.casefold()
    assert "shim_model_start" not in source.casefold()


def test_source_has_no_db_review_approve_or_table_loop_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_generated_full_auto_m0_launcher.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "db",
        "database",
        "review_service",
        "approve",
        "table_loop",
        "fastapi",
        "sqlite",
        "sqlalchemy",
    ):
        assert forbidden not in import_tokens


def _run_launcher(
    tmp_path: Path,
    *,
    players: int = 3,
    max_rounds: int = 3,
    omit: tuple[str, ...] = (),
    extra: tuple[str, ...] = (),
    output_dir: Path | None = None,
) -> LauncherResult:
    actual_output_dir = output_dir or tmp_path / "phase27e"
    args = [
        "--output-dir",
        str(actual_output_dir),
        "--players",
        str(players),
        "--max-rounds",
        str(max_rounds),
        *FLAGS,
        *extra,
    ]
    filtered_args = [arg for arg in args if arg not in set(omit)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_full_auto_m0_launcher(
        filtered_args,
        stdout=stdout,
        stderr=stderr,
    )
    return LauncherResult(
        code=code,
        stdout=stdout.getvalue(),
        stderr=stderr.getvalue(),
        output_dir=actual_output_dir,
    )


def _launcher_artifact_text_without_allowed_boundaries(result: LauncherResult) -> str:
    text_parts: list[str] = []
    for path in (
        result.status_json_path,
        result.status_md_path,
        *(result.output_dir / name for name in EXPECTED_BUNDLE_ARTIFACTS),
    ):
        if path.exists():
            text_parts.append(path.read_text(encoding="utf-8"))
    text = "\n".join(text_parts)
    replacements = {
        "No table-loop": "table-loop-not-run",
        "table_loop_used": "table-loop-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "review_enqueued": "review-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "canonical_state_mutated": "canonical-boundary-field",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "No real provider": "real-provider-not-used",
        "real_provider_touched": "real-provider-boundary-field",
        "not_authoritative": "not-authoritative-field",
        "Requires human review for handoff": "human-review-required-for-handoff",
        "behavior_memory_updated": "behavior-memory-boundary-field",
    }
    for source, replacement in replacements.items():
        text = text.replace(source, replacement)
    return text
