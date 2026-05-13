from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from coc_runner.cli import ai_sandbox_live_shadow_loop_preview
from coc_runner.cli.ai_sandbox_live_shadow_loop_preview import (
    run_ai_sandbox_live_shadow_loop_preview,
)


def _args(output_dir: Path, **overrides: object) -> list[str]:
    payload = {
        "sample": "fog-hotel-live-fake",
        "rounds": "2",
        "players": "2",
        "base_url": "http://127.0.0.1:11500/generate",
        "output_dir": str(output_dir),
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "allow_localhost_provider": True,
    }
    payload.update(overrides)
    args = [
        "--sample",
        str(payload["sample"]),
        "--rounds",
        str(payload["rounds"]),
        "--players",
        str(payload["players"]),
        "--output-dir",
        str(payload["output_dir"]),
    ]
    if payload.get("base_url") is not None:
        args.extend(["--base-url", str(payload["base_url"])])
    if payload.get("shadow_preview_ack"):
        args.append("--shadow-preview-ack")
    if payload.get("drift_warning_ack"):
        args.append("--drift-warning-ack")
    if payload.get("allow_localhost_provider"):
        args.append("--allow-localhost-provider")
    return args


def _run(output_dir: Path, **overrides: object) -> tuple[int, str, str]:
    stdout = StringIO()
    stderr = StringIO()
    code = run_ai_sandbox_live_shadow_loop_preview(
        _args(output_dir, **overrides),
        stdout=stdout,
        stderr=stderr,
    )
    return code, stdout.getvalue(), stderr.getvalue()


def _artifact_text(output_dir: Path) -> str:
    texts = []
    for path in output_dir.iterdir():
        if path.is_file():
            texts.append(path.read_text(encoding="utf-8"))
    return "\n".join(texts)


def test_cli_sample_writes_all_expected_live_shadow_loop_artifacts(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path)

    assert code == 0, stderr
    assert (tmp_path / "live-shadow-loop-read-model.json").exists()
    assert (tmp_path / "live-shadow-loop-preview.md").exists()
    assert (tmp_path / "live-shadow-loop-report.html").exists()
    assert (tmp_path / "live-shadow-loop-run-summary.md").exists()
    assert (tmp_path / "live-shadow-loop-smoke-placeholder.json").exists()


def test_stdout_summary_contains_stop_reason_and_output_paths(tmp_path: Path) -> None:
    code, stdout, _ = _run(tmp_path)
    payload = json.loads(stdout)

    assert code == 0
    assert payload["stop_reason"] == "max_rounds_reached"
    assert payload["outputs"]["read_model_json"].endswith(
        "live-shadow-loop-read-model.json"
    )
    assert payload["outputs"]["report_html"].endswith("live-shadow-loop-report.html")


def test_markdown_contains_live_adapter_fake_shadow_loop_and_synthetic_memory(
    tmp_path: Path,
) -> None:
    _run(tmp_path)
    markdown = (tmp_path / "live-shadow-loop-preview.md").read_text(encoding="utf-8")

    assert "live-adapter-fake" in markdown
    assert "shadow loop" in markdown
    assert "synthetic memory" in markdown


def test_markdown_contains_safety_boundary_copy(tmp_path: Path) -> None:
    _run(tmp_path)
    markdown = (tmp_path / "live-shadow-loop-preview.md").read_text(encoding="utf-8")

    assert "no DB write" in markdown
    assert "no model call" in markdown
    assert "no auto approve" in markdown
    assert "no table-loop" in markdown


def test_json_contains_canonical_state_mutated_false(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = json.loads(
        (tmp_path / "live-shadow-loop-read-model.json").read_text(encoding="utf-8")
    )

    assert payload["canonical_state_mutated"] is False


def test_json_contains_not_authoritative_true(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = json.loads(
        (tmp_path / "live-shadow-loop-read-model.json").read_text(encoding="utf-8")
    )

    assert payload["not_authoritative"] is True


def test_json_contains_requires_human_review_true(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = json.loads(
        (tmp_path / "live-shadow-loop-read-model.json").read_text(encoding="utf-8")
    )

    assert payload["requires_human_review"] is True


def test_json_contains_db_unchanged_true(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = json.loads(
        (tmp_path / "live-shadow-loop-read-model.json").read_text(encoding="utf-8")
    )

    assert payload["db_unchanged"] is True


def test_html_contains_shadow_loop_preview_heading(tmp_path: Path) -> None:
    _run(tmp_path)
    html = (tmp_path / "live-shadow-loop-report.html").read_text(encoding="utf-8")

    assert "AI Sandbox Shadow Loop Preview" in html


def test_smoke_placeholder_json_exists(tmp_path: Path) -> None:
    _run(tmp_path)

    assert (tmp_path / "live-shadow-loop-smoke-placeholder.json").exists()


def test_missing_base_url_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, base_url=None)

    assert code == 2
    assert "base_url_required" in stderr


def test_non_localhost_base_url_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, base_url="https://example.com/generate")

    assert code == 2
    assert "non_localhost_base_url" in stderr


def test_missing_allow_localhost_provider_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, allow_localhost_provider=False)

    assert code == 2
    assert "allow_localhost_provider_required" in stderr


def test_missing_shadow_preview_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, shadow_preview_ack=False)

    assert code == 2
    assert "shadow_preview_ack_required" in stderr


def test_missing_drift_warning_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, drift_warning_ack=False)

    assert code == 2
    assert "drift_warning_ack_required" in stderr


def test_rounds_zero_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, rounds="0")

    assert code == 2
    assert "invalid_rounds" in stderr


def test_rounds_above_two_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, rounds="3")

    assert code == 2
    assert "invalid_rounds" in stderr


def test_players_zero_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, players="0")

    assert code == 2
    assert "invalid_players" in stderr


def test_players_above_four_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, players="5")

    assert code == 2
    assert "invalid_players" in stderr


def test_unknown_sample_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, sample="other")

    assert code == 2
    assert "unknown_sample" in stderr


def test_output_artifacts_have_no_raw_context_model_or_provider_markers(
    tmp_path: Path,
) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path).casefold()

    assert "raw_context" not in text
    assert "raw_model_output" not in text
    assert "raw_provider_envelope" not in text


def test_output_artifacts_have_no_secret_markers(tmp_path: Path) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path).casefold()

    assert "secret_state_refs" not in text
    assert "private_notes" not in text
    assert "ai_player_secret_marker" not in text


def test_output_artifacts_have_no_direct_mutate_or_authoritative_apply_markers(
    tmp_path: Path,
) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path).casefold()

    assert "execute_directly" not in text
    assert "mutate_state" not in text
    assert "authoritative_apply" not in text


def test_output_artifacts_do_not_imply_production_or_autonomous_behavior(
    tmp_path: Path,
) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path).casefold()

    assert "production ai enabled" not in text
    assert "autonomous campaign" not in text
    assert "live autonomous" not in text
    assert "autopilot" not in text
    assert "auto approve enabled" not in text
    assert "no auto approve" in text


def test_cli_uses_fake_live_adapters_only() -> None:
    source = Path(ai_sandbox_live_shadow_loop_preview.__file__).read_text(
        encoding="utf-8"
    )

    assert "class _FakeDryRunClient" in source
    assert "AiSandboxLiveShadowLoopService" in source
    assert "subprocess" not in source


def test_cli_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_live_shadow_loop_preview.__file__).read_text(
        encoding="utf-8"
    )

    assert "SessionService" not in source
    assert "repository" not in source.lower()
    assert "from coc_runner.infrastructure" not in source


def test_cli_has_no_provider_shim_or_model_runtime_import() -> None:
    source = Path(ai_sandbox_live_shadow_loop_preview.__file__).read_text(
        encoding="utf-8"
    )

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_live_shadow_loop_preview.__file__).read_text(
        encoding="utf-8"
    )

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
