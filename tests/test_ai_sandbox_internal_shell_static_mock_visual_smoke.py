from __future__ import annotations

import hashlib
import re
from pathlib import Path

from coc_runner.cli.ai_sandbox_internal_shell_static_mock import (
    run_ai_sandbox_internal_shell_static_mock,
)
from scripts.visual_smoke_internal_shell_static_mock import (
    run_visual_smoke,
    scan_html_source,
)


def test_helper_passes_safe_static_mock_html(tmp_path: Path) -> None:
    html_path = _write_static_mock_html(tmp_path)

    payload = run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "out",
        width=1280,
        height=720,
        skip_screenshot=True,
    )

    assert payload["success"] is True
    assert payload["source_success"] is True
    assert Path(str(payload["json_path"])).exists()
    assert Path(str(payload["report_path"])).exists()


def test_helper_checks_required_header_text() -> None:
    result = scan_html_source("<html><body></body></html>")

    assert result["source_success"] is False
    assert "AI Sandbox" in result["missing_required_text"]
    assert "Internal shell mock" in result["missing_required_text"]


def test_helper_checks_safety_boundary_cards(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert "No DB write" in payload["required_text"]
    assert "No provider required" in payload["required_text"]
    assert "No review enqueue" in payload["required_text"]
    assert payload["missing_required_text"] == []


def test_helper_checks_sandbox_mode_texts(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert "Fake full-auto sandbox" in payload["required_text"]
    assert "Provider-backed one-round mocked" in payload["required_text"]
    assert "Provider real-mode fake-server evidence" in payload["required_text"]
    assert "Manual provider smoke optional/skipped" in payload["required_text"]


def test_helper_checks_artifact_browser_text(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert "Artifact Browser" in payload["required_text"]
    assert payload["source_success"] is True


def test_helper_checks_m0_demo_card_texts(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    for label in (
        "Generated Full-Auto M0 Demo",
        "Mock-provider cyber-cricket preview",
        "Ready",
        "Generated scenario",
        "Generated party",
        "AI KP + AI PL multi-round run",
        "HTML report",
        "Visual smoke",
        "Index / manifest",
        "Replay / Observer Viewer",
        "CoC rule cue summary",
        "Clue progression",
        "Variant Gallery",
        "Seeded variant gallery",
        "fog-hotel",
        "locked-museum",
        "midnight-train",
        "Cyber-cricket variant gallery",
        "Scenario premise comparison",
        "Replay viewer links",
        "Telemetry diagnostic gallery",
        "塞博斗蛐蛐可看性诊断",
        "Cyber-cricket telemetry diagnostic gallery",
        "viewer_readiness_score",
        "run_quality_label",
        "demo-ready",
        "needs-more-clues",
        "stopped-for-adjudication",
        "needs-more-player-action",
        "需要更多线索",
        "需要 Keeper 裁定",
        "需要更多玩家行动",
        "M0 demo index path",
        "M0 demo manifest path",
        "M0 demo replay viewer HTML path",
        "M0 demo replay viewer Markdown path",
        "M0 demo replay viewer smoke path",
        "Variant gallery index path",
        "Variant gallery manifest path",
        "Variant gallery smoke path",
        "Telemetry diagnostic gallery path",
        "Telemetry diagnostic gallery JSON path",
        "Telemetry diagnostic gallery smoke path",
        "M0 demo launcher command",
        "M0 demo visual smoke command",
        "Variant gallery build command",
        "Variant gallery visual smoke command",
        "Command-copy actions",
        "Copy M0 launcher command",
        "Copy visual smoke command",
        "Open generated index path",
        "Open replay viewer path",
        "Copy variant gallery build command",
        "Copy variant gallery visual smoke command",
        "Open variant gallery path",
        "Open telemetry diagnostic gallery path",
        "Copy real-provider manual smoke template",
        "copy_only=true",
        "exec_bound=false",
        "mutation_callback_bound=false",
        "Requires operator action",
        "No process manager",
        "No auto-start model",
    ):
        assert label in payload["required_text"]
    assert payload["missing_required_text"] == []


def test_helper_checks_m0_demo_disabled_action_texts(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    for label in (
        "Open local file",
        "Run real provider",
        "Enqueue review",
        "Apply canonical mutation",
    ):
        assert label in payload["required_text"]
    assert payload["source_success"] is True


def test_helper_checks_placeholder_sections(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert "Run Launcher Placeholder" in payload["required_text"]
    assert "Run History / Replay Placeholder" in payload["required_text"]
    assert "Observer Report Viewer Placeholder" in payload["required_text"]
    assert "Review Handoff Viewer Placeholder" in payload["required_text"]


def test_helper_checks_diagnostics_panel(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert "Diagnostics / Safety Scan Panel" in payload["required_text"]
    assert payload["source_success"] is True


def test_helper_supports_skip_screenshot(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert payload["screenshot_attempted"] is False
    assert payload["screenshot_captured"] is False
    assert payload["screenshot_error"] == "skipped"


def test_helper_rejects_raw_context(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "raw_context")


def test_helper_rejects_raw_provider_envelope(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "raw_provider_envelope")


def test_helper_rejects_raw_model_output(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "raw_model_output")


def test_helper_rejects_session_json(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "session_json")


def test_helper_rejects_private_notes(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "private_notes")


def test_helper_rejects_secret_state_refs(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "secret_state_refs")


def test_helper_rejects_ai_player_secret_marker(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "AI_PLAYER_SECRET_MARKER")


def test_helper_rejects_authoritative_apply(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "authoritative_apply")


def test_helper_rejects_enqueue_review(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "enqueue_review")


def test_helper_rejects_approve_action(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "approve_action")


def test_helper_rejects_table_loop(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "table_loop")


def test_helper_rejects_production_ai_enabled(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "production_ai_enabled")


def test_helper_rejects_autonomous_canonical(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "autonomous_canonical")


def test_helper_rejects_canonical_progression(tmp_path: Path) -> None:
    assert _rejected_forbidden(tmp_path, "canonical_progression")


def test_helper_rejects_script_tag(tmp_path: Path) -> None:
    payload = _run_with_extra_text(tmp_path, "<script>alert(1)</script>")

    assert payload["source_success"] is False
    assert payload["script_tag_hits"] == ["<script"]


def test_helper_rejects_remote_asset_reference(tmp_path: Path) -> None:
    payload = _run_with_extra_text(tmp_path, '<link href="https://example.invalid/app.js">')

    assert payload["source_success"] is False
    assert payload["external_asset_hits"]


def test_helper_rejects_misleading_production_ui_route_wording(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "production UI route enabled")


def test_helper_rejects_misleading_real_provider_started_wording(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "real provider started")


def test_helper_rejects_misleading_review_enqueued_wording(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "review was enqueued")


def test_helper_rejects_misleading_behavior_memory_updated_wording(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "behavior memory updated")


def test_helper_source_has_no_runtime_service_imports() -> None:
    source = Path("scripts/visual_smoke_internal_shell_static_mock.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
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


def _run_safe_smoke(tmp_path: Path) -> dict[str, object]:
    return run_visual_smoke(
        html_path=_write_static_mock_html(tmp_path),
        output_dir=tmp_path / "out",
        width=1280,
        height=720,
        skip_screenshot=True,
    )


def _rejected_forbidden(tmp_path: Path, marker: str) -> bool:
    payload = _run_with_extra_text(tmp_path, marker)
    return payload["source_success"] is False and marker in payload["forbidden_marker_hits"]


def _rejected_misleading(tmp_path: Path, phrase: str) -> bool:
    payload = _run_with_extra_text(tmp_path, phrase)
    return payload["source_success"] is False and phrase in payload["misleading_phrase_hits"]


def _run_with_extra_text(tmp_path: Path, extra: str) -> dict[str, object]:
    html_path = _write_static_mock_html(tmp_path)
    html_path.write_text(
        html_path.read_text(encoding="utf-8") + f"\n<p>{extra}</p>",
        encoding="utf-8",
    )
    return run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "out",
        width=1280,
        height=720,
        skip_screenshot=True,
    )


def _write_static_mock_html(tmp_path: Path) -> Path:
    safe_dir = tmp_path.parent / f"safe-static-mock-{_stable_suffix(tmp_path)}"
    output = safe_dir / "ai-sandbox-internal-shell-mock.html"
    exit_code = run_ai_sandbox_internal_shell_static_mock(
        [
            "--sample",
            "artifact-browser",
            "--output",
            str(output),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ]
    )
    assert exit_code == 0
    return output


def _stable_suffix(path: Path) -> str:
    return hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:12]
