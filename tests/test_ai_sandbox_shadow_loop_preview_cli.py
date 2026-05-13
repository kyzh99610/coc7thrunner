from __future__ import annotations

import io
import json
from pathlib import Path

from coc_runner.cli import ai_sandbox_shadow_loop_preview
from coc_runner.cli.ai_sandbox_shadow_loop_preview import (
    run_ai_sandbox_shadow_loop_preview,
)


def _run(tmp_path: Path, *extra_args: str):
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_shadow_loop_preview(
        [
            "--sample",
            "fog-hotel-loop",
            "--rounds",
            "2",
            "--players",
            "2",
            "--output-dir",
            str(tmp_path),
            "--shadow-preview-ack",
            "--drift-warning-ack",
            *extra_args,
        ],
        stdout=stdout,
        stderr=stderr,
    )
    return code, stdout.getvalue(), stderr.getvalue()


def _run_raw(args: list[str]):
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_shadow_loop_preview(args, stdout=stdout, stderr=stderr)
    return code, stdout.getvalue(), stderr.getvalue()


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _artifact_text(output_dir: Path) -> str:
    parts = []
    for path in sorted(output_dir.glob("shadow-loop-*")):
        parts.append(path.read_text(encoding="utf-8"))
    return "\n".join(parts)


def test_cli_sample_writes_all_expected_artifacts(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path)

    assert code == 0, stderr
    assert (tmp_path / "shadow-loop-read-model.json").exists()
    assert (tmp_path / "shadow-loop-preview.md").exists()
    assert (tmp_path / "shadow-loop-report.html").exists()
    assert (tmp_path / "shadow-loop-run-summary.md").exists()
    assert (tmp_path / "shadow-loop-smoke-placeholder.json").exists()


def test_stdout_summary_contains_stop_reason_and_output_paths(tmp_path: Path) -> None:
    code, stdout, _ = _run(tmp_path)
    payload = json.loads(stdout)

    assert code == 0
    assert payload["stop_reason"] == "max_rounds_reached"
    assert "shadow-loop-read-model.json" in payload["outputs"]["read_model_json"]
    assert "shadow-loop-report.html" in payload["outputs"]["report_html"]


def test_markdown_contains_fake_port_shadow_loop_and_synthetic_memory(tmp_path: Path) -> None:
    _run(tmp_path)
    markdown = (tmp_path / "shadow-loop-preview.md").read_text(encoding="utf-8")

    assert "fake-port" in markdown
    assert "shadow loop" in markdown
    assert "synthetic memory" in markdown


def test_markdown_contains_safety_copy(tmp_path: Path) -> None:
    _run(tmp_path)
    markdown = (tmp_path / "shadow-loop-preview.md").read_text(encoding="utf-8")

    assert "no DB write" in markdown
    assert "no model call" in markdown
    assert "no auto approve" in markdown
    assert "no table-loop" in markdown


def test_json_contains_canonical_state_mutated_false(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = _read_json(tmp_path / "shadow-loop-read-model.json")

    assert payload["canonical_state_mutated"] is False


def test_json_contains_not_authoritative_true(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = _read_json(tmp_path / "shadow-loop-read-model.json")

    assert payload["not_authoritative"] is True


def test_json_contains_requires_human_review_true(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = _read_json(tmp_path / "shadow-loop-read-model.json")

    assert payload["requires_human_review"] is True


def test_json_contains_db_unchanged_true(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = _read_json(tmp_path / "shadow-loop-read-model.json")

    assert payload["db_unchanged"] is True


def test_html_contains_shadow_loop_preview_title(tmp_path: Path) -> None:
    _run(tmp_path)
    html = (tmp_path / "shadow-loop-report.html").read_text(encoding="utf-8")

    assert "AI Sandbox Shadow Loop Preview" in html


def test_smoke_placeholder_json_exists(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = _read_json(tmp_path / "shadow-loop-smoke-placeholder.json")

    assert payload["kind"] == "shadow_loop_smoke_placeholder"


def test_missing_shadow_preview_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run_raw(
        [
            "--sample",
            "fog-hotel-loop",
            "--rounds",
            "2",
            "--players",
            "2",
            "--output-dir",
            str(tmp_path),
            "--drift-warning-ack",
        ]
    )

    assert code == 2
    assert "shadow_preview_ack_required" in stderr


def test_missing_drift_warning_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run_raw(
        [
            "--sample",
            "fog-hotel-loop",
            "--rounds",
            "2",
            "--players",
            "2",
            "--output-dir",
            str(tmp_path),
            "--shadow-preview-ack",
        ]
    )

    assert code == 2
    assert "drift_warning_ack_required" in stderr


def test_rounds_zero_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run_raw(
        [
            "--sample",
            "fog-hotel-loop",
            "--rounds",
            "0",
            "--players",
            "2",
            "--output-dir",
            str(tmp_path),
            "--shadow-preview-ack",
            "--drift-warning-ack",
        ]
    )

    assert code == 2
    assert "invalid_rounds" in stderr


def test_rounds_above_three_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run_raw(
        [
            "--sample",
            "fog-hotel-loop",
            "--rounds",
            "4",
            "--players",
            "2",
            "--output-dir",
            str(tmp_path),
            "--shadow-preview-ack",
            "--drift-warning-ack",
        ]
    )

    assert code == 2
    assert "invalid_rounds" in stderr


def test_players_zero_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run_raw(
        [
            "--sample",
            "fog-hotel-loop",
            "--rounds",
            "2",
            "--players",
            "0",
            "--output-dir",
            str(tmp_path),
            "--shadow-preview-ack",
            "--drift-warning-ack",
        ]
    )

    assert code == 2
    assert "invalid_players" in stderr


def test_players_above_four_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run_raw(
        [
            "--sample",
            "fog-hotel-loop",
            "--rounds",
            "2",
            "--players",
            "5",
            "--output-dir",
            str(tmp_path),
            "--shadow-preview-ack",
            "--drift-warning-ack",
        ]
    )

    assert code == 2
    assert "invalid_players" in stderr


def test_unknown_sample_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run_raw(
        [
            "--sample",
            "unknown",
            "--rounds",
            "2",
            "--players",
            "2",
            "--output-dir",
            str(tmp_path),
            "--shadow-preview-ack",
            "--drift-warning-ack",
        ]
    )

    assert code == 2
    assert "unknown_sample" in stderr


def test_output_artifacts_contain_no_raw_context_model_or_provider_markers(tmp_path: Path) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path)

    assert "raw_context" not in text
    assert "raw_model_output" not in text
    assert "raw_provider_envelope" not in text


def test_output_artifacts_contain_no_secret_markers(tmp_path: Path) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path).casefold()

    assert "secret_state_refs" not in text
    assert "private_notes" not in text
    assert "ai_player_secret_marker" not in text


def test_output_artifacts_contain_no_direct_mutation_markers(tmp_path: Path) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path)

    assert "execute_directly" not in text
    assert "mutate_state" not in text
    assert "authoritative_apply" not in text


def test_output_artifacts_do_not_imply_production_ai_or_autonomy(tmp_path: Path) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path).casefold()

    assert "production ai enabled" not in text
    assert "autonomous campaign" not in text
    assert "live autonomous" not in text
    assert "autopilot" not in text
    assert "auto approve enabled" not in text


def test_cli_source_uses_fake_ports_only() -> None:
    source = Path(ai_sandbox_shadow_loop_preview.__file__).read_text(encoding="utf-8")

    assert "_FakeContextLoader" in source
    assert "_FakeDryRunClient" in source
    assert "_FakeDbProbe" in source


def test_cli_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_shadow_loop_preview.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_cli_has_no_provider_shim_or_model_import() -> None:
    source = Path(ai_sandbox_shadow_loop_preview.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_shadow_loop_preview.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
