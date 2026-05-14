from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from coc_runner.cli import ai_sandbox_one_round_live_shadow_loop_preview
from coc_runner.cli.ai_sandbox_one_round_live_shadow_loop_preview import (
    run_ai_sandbox_one_round_live_shadow_loop_preview,
)


def _args(output_dir: Path, **overrides: object) -> list[str]:
    payload = {
        "sample": "fog-hotel-one-round-fake",
        "db_url": "sqlite:///fake-one-round-shadow.db",
        "session_id": "session-fake-fog-hotel",
        "keeper_actor": "keeper",
        "player_actor": "investigator-1",
        "base_url": "http://127.0.0.1:11500/generate",
        "timeout_seconds": "30",
        "output_dir": str(output_dir),
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "allow_localhost_provider": True,
        "dry_run_only": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "no_review_enqueue": True,
    }
    payload.update(overrides)
    args: list[str] = []
    if payload.get("sample") is not None:
        args.extend(["--sample", str(payload["sample"])])
    if payload.get("db_url") is not None:
        args.extend(["--db-url", str(payload["db_url"])])
    if payload.get("session_id") is not None:
        args.extend(["--session-id", str(payload["session_id"])])
    if payload.get("keeper_actor") is not None:
        args.extend(["--keeper-actor", str(payload["keeper_actor"])])
    if payload.get("player_actor") is not None:
        args.extend(["--player-actor", str(payload["player_actor"])])
    if payload.get("base_url") is not None:
        args.extend(["--base-url", str(payload["base_url"])])
    if payload.get("timeout_seconds") is not None:
        args.extend(["--timeout-seconds", str(payload["timeout_seconds"])])
    if payload.get("output_dir") is not None:
        args.extend(["--output-dir", str(payload["output_dir"])])
    if payload.get("shadow_preview_ack"):
        args.append("--shadow-preview-ack")
    if payload.get("drift_warning_ack"):
        args.append("--drift-warning-ack")
    if payload.get("allow_localhost_provider"):
        args.append("--allow-localhost-provider")
    if payload.get("dry_run_only"):
        args.append("--dry-run-only")
    if payload.get("no_auto_approve"):
        args.append("--no-auto-approve")
    if payload.get("no_table_loop"):
        args.append("--no-table-loop")
    if payload.get("no_review_enqueue"):
        args.append("--no-review-enqueue")
    return args


def _run(output_dir: Path, **overrides: object) -> tuple[int, str, str]:
    stdout = StringIO()
    stderr = StringIO()
    code = run_ai_sandbox_one_round_live_shadow_loop_preview(
        _args(output_dir, **overrides),
        stdout=stdout,
        stderr=stderr,
    )
    return code, stdout.getvalue(), stderr.getvalue()


def _artifact_text(output_dir: Path) -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in output_dir.iterdir()
        if path.is_file()
    )


def _strip_allowed_boundary_phrases(text: str) -> str:
    normalized = text.casefold()
    for phrase in (
        "no_auto_approve",
        "no auto approve",
        "no-auto-approve",
        "no_table_loop",
        "no table-loop",
        "no table loop",
        "no-table-loop",
    ):
        normalized = normalized.replace(phrase, "")
    return normalized


def test_cli_sample_writes_all_five_artifacts(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path)

    assert code == 0, stderr
    assert (tmp_path / "live-shadow-loop-read-model.json").exists()
    assert (tmp_path / "live-shadow-loop-preview.md").exists()
    assert (tmp_path / "live-shadow-loop-report.html").exists()
    assert (tmp_path / "live-shadow-loop-run-summary.md").exists()
    assert (tmp_path / "live-shadow-loop-smoke-placeholder.json").exists()


def test_stdout_contains_success_stop_reason_and_artifact_paths(tmp_path: Path) -> None:
    code, stdout, _ = _run(tmp_path)
    payload = json.loads(stdout)

    assert code == 0
    assert payload["success"] is True
    assert payload["stop_reason"] == "max_rounds_reached"
    assert payload["outputs"]["read_model_json"].endswith("live-shadow-loop-read-model.json")
    assert payload["outputs"]["report_html"].endswith("live-shadow-loop-report.html")


def test_json_contains_boundary_flags(tmp_path: Path) -> None:
    _run(tmp_path)
    payload = json.loads(
        (tmp_path / "live-shadow-loop-read-model.json").read_text(encoding="utf-8")
    )

    assert payload["canonical_state_mutated"] is False
    assert payload["not_authoritative"] is True
    assert payload["requires_human_review"] is True
    assert payload["db_unchanged"] is True


def test_markdown_includes_one_round_live_shadow_loop_and_fake_adapter(tmp_path: Path) -> None:
    _run(tmp_path)
    markdown = (tmp_path / "live-shadow-loop-preview.md").read_text(encoding="utf-8")

    assert "one-round" in markdown
    assert "live shadow loop" in markdown
    assert "fake-adapter" in markdown


def test_markdown_includes_safety_boundaries(tmp_path: Path) -> None:
    _run(tmp_path)
    markdown = (tmp_path / "live-shadow-loop-preview.md").read_text(encoding="utf-8")

    assert "no DB write" in markdown
    assert "no model call" in markdown
    assert "no auto approve" in markdown
    assert "no table-loop" in markdown


def test_html_contains_live_shadow_loop_preview_heading(tmp_path: Path) -> None:
    _run(tmp_path)
    html = (tmp_path / "live-shadow-loop-report.html").read_text(encoding="utf-8")

    assert "AI Sandbox Live Shadow Loop Preview" in html


def test_smoke_placeholder_exists(tmp_path: Path) -> None:
    _run(tmp_path)

    assert (tmp_path / "live-shadow-loop-smoke-placeholder.json").exists()


def test_missing_sample_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, sample=None)

    assert code == 2
    assert "missing_sample" in stderr


def test_unknown_sample_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, sample="other")

    assert code == 2
    assert "unknown_sample" in stderr


def test_missing_db_url_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, db_url=None)

    assert code == 2
    assert "missing_db_url" in stderr


def test_missing_session_id_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, session_id=None)

    assert code == 2
    assert "missing_session_id" in stderr


def test_same_keeper_player_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, player_actor="keeper")

    assert code == 2
    assert "duplicate_actor_id" in stderr


def test_non_localhost_base_url_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, base_url="https://example.com/generate")

    assert code == 2
    assert "non_localhost_base_url" in stderr


def test_missing_shadow_preview_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, shadow_preview_ack=False)

    assert code == 2
    assert "shadow_preview_ack_required" in stderr


def test_missing_drift_warning_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, drift_warning_ack=False)

    assert code == 2
    assert "drift_warning_ack_required" in stderr


def test_missing_allow_localhost_provider_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, allow_localhost_provider=False)

    assert code == 2
    assert "allow_localhost_provider_required" in stderr


def test_missing_dry_run_only_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, dry_run_only=False)

    assert code == 2
    assert "dry_run_only_required" in stderr


def test_missing_no_auto_approve_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, no_auto_approve=False)

    assert code == 2
    assert "no_auto_approve_required" in stderr


def test_missing_no_table_loop_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, no_table_loop=False)

    assert code == 2
    assert "no_table_loop_required" in stderr


def test_missing_no_review_enqueue_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, no_review_enqueue=False)

    assert code == 2
    assert "no_review_enqueue_required" in stderr


def test_timeout_zero_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, timeout_seconds="0")

    assert code == 2
    assert "invalid_timeout_seconds" in stderr


def test_timeout_too_high_rejected(tmp_path: Path) -> None:
    code, _, stderr = _run(tmp_path, timeout_seconds="121")

    assert code == 2
    assert "invalid_timeout_seconds" in stderr


def test_artifacts_contain_no_raw_context_model_or_provider_markers(tmp_path: Path) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path).casefold()

    assert "raw_context" not in text
    assert "raw_model_output" not in text
    assert "raw_provider_envelope" not in text


def test_artifacts_contain_no_secret_private_markers(tmp_path: Path) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path).casefold()

    assert "secret_state_refs" not in text
    assert "private_notes" not in text
    assert "ai_player_secret_marker" not in text


def test_artifacts_contain_no_direct_mutate_approve_markers(tmp_path: Path) -> None:
    _run(tmp_path)
    text = _artifact_text(tmp_path).casefold()

    assert "execute_directly" not in text
    assert "mutate_state" not in text
    assert "authoritative_apply" not in text
    assert "enqueue_review" not in text
    assert "approve_action" not in text


def test_artifacts_do_not_imply_production_or_autonomous_runner(tmp_path: Path) -> None:
    _run(tmp_path)
    text = _strip_allowed_boundary_phrases(_artifact_text(tmp_path))

    assert "production ai enabled" not in text
    assert "autonomous campaign" not in text
    assert "live autonomous" not in text
    assert "autopilot" not in text
    assert "auto approve enabled" not in text
    assert "table_loop" not in text


def test_cli_uses_fake_adapters_only() -> None:
    source = Path(ai_sandbox_one_round_live_shadow_loop_preview.__file__).read_text(
        encoding="utf-8"
    )

    assert "class _FakeDbProbeAdapter" in source
    assert "class _FakeDryRunClientAdapter" in source
    assert "AiSandboxOneRoundLiveShadowLoopService" in source
    assert "subprocess" not in source


def test_cli_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_one_round_live_shadow_loop_preview.__file__).read_text(
        encoding="utf-8"
    )

    assert "SessionService" not in source
    assert "repository" not in source.lower()
    assert "from coc_runner.infrastructure" not in source


def test_cli_has_no_provider_shim_model_import() -> None:
    source = Path(ai_sandbox_one_round_live_shadow_loop_preview.__file__).read_text(
        encoding="utf-8"
    )

    assert "local_provider_generate_shim" not in source
    assert "ProviderModelAgent" not in source
    assert "AiModelOutputAdapter" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_has_no_api_table_loop_or_ui_import() -> None:
    source = Path(ai_sandbox_one_round_live_shadow_loop_preview.__file__).read_text(
        encoding="utf-8"
    )

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
    assert "electron" not in source.lower()
