from __future__ import annotations

import io
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_artifact_browser_contract import (
    AiSandboxArtifactBrowserKind,
    AiSandboxArtifactBrowserSourceMode,
)
from coc_runner.application.ai_sandbox_artifact_browser_fixtures import (
    build_sample_artifact_browser_view_model,
)
from coc_runner.cli import ai_sandbox_internal_shell_static_mock as static_mock
from coc_runner.cli.ai_sandbox_internal_shell_static_mock import (
    run_ai_sandbox_internal_shell_static_mock,
)


def test_cli_renders_static_html_mock(tmp_path: Path) -> None:
    exit_code, _, _ = _run_cli(tmp_path)

    assert exit_code == 0
    assert _output_path(tmp_path).exists()


@pytest.mark.parametrize(
    "text",
    (
        "AI Sandbox",
        "Internal shell mock",
        "Sandbox only",
        "Artifacts only",
        "Not authoritative",
        "No canonical mutation",
        "Safety Boundary Cards",
        "No DB write",
        "No provider required",
        "No review enqueue",
        "No behavior memory update",
        "Available Sandbox Modes",
        "Fake full-auto sandbox",
        "Provider-backed one-round mocked",
        "Provider real-mode fake-server evidence",
        "Review handoff preview",
        "Artifact Browser",
        "Run Launcher Placeholder",
        "Run History / Replay Placeholder",
        "Observer Report Viewer Placeholder",
        "Review Handoff Viewer Placeholder",
        "Diagnostics / Safety Scan Panel",
        "Generated Full-Auto M0 Demo",
        "Mock-provider cyber-cricket preview",
        "Ready",
        "Artifact-only",
        "Open local file",
        "Open generated-full-auto-m0-demo-index.html",
    ),
)
def test_html_contains_required_static_mock_text(tmp_path: Path, text: str) -> None:
    _run_cli(tmp_path)

    assert text in _html(tmp_path)


def test_html_includes_items_from_all_phase21c_source_modes(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    html = _html(tmp_path)
    for source_mode in AiSandboxArtifactBrowserSourceMode:
        assert source_mode.value in html


def test_html_includes_artifact_kind_names(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    html = _html(tmp_path)
    for artifact_kind in AiSandboxArtifactBrowserKind:
        assert artifact_kind.value in html


@pytest.mark.parametrize(
    "text",
    (
        "Generated scenario: yes",
        "Generated party: yes",
        "AI KP + AI PL multi-round run: yes",
        "HTML report: yes",
        "Visual smoke: yes",
        "Index / manifest: yes",
        "Replay / Observer Viewer: yes",
        "CoC rule cue summary: yes",
        "Clue progression: yes",
        "Variant Gallery: yes",
        "Seeded variant gallery: yes",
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
        "Real-provider manual smoke templates",
        "Locale-aware command templates",
        "--display-locale zh-CN",
        "Real-provider readiness",
        "not_ready_missing_endpoint",
        "OpenAI-compatible",
        "Ollama generate",
        "llama.cpp completion",
        "Requires operator-verified endpoint",
        "Raw provider body never persisted",
        "operator-provided localhost endpoint",
        "provider preset selected",
        "shim/model already running",
        "operator-verified endpoint",
        "raw provider body never persisted",
        "no process manager",
        "no retry",
        "no DB write",
        "no review enqueue",
        "no canonical mutation",
        "no table-loop",
        "openai-compatible-chat",
        "ollama-generate",
        "llama-cpp-completion",
        "players=2",
        "max_rounds=1",
        "Do not guess endpoint",
        "Do not auto-start model",
        "Do not use non-localhost provider",
        "Do not persist raw provider body",
        "display_locale=zh-CN",
        "language_preference=zh-CN-first",
        "build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-m0-demo-index.html",
        "build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-m0-demo-manifest.json",
        "build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-replay-viewer.html",
        "build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-replay-viewer.md",
        "build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-replay-viewer-smoke.json",
        "Variant gallery index",
        "Variant gallery manifest",
        "Variant gallery visual smoke",
        "build-artifacts\\local-model-baseline\\phase28b\\generated-full-auto-variant-gallery-index.html",
        "build-artifacts\\local-model-baseline\\phase28b\\generated-full-auto-variant-gallery-manifest.json",
        "build-artifacts\\local-model-baseline\\phase28b\\generated-full-auto-variant-gallery-smoke.json",
        "build-artifacts\\local-model-baseline\\phase36d\\cyber-cricket-telemetry-diagnostic-gallery.html",
        "build-artifacts\\local-model-baseline\\phase36d\\cyber-cricket-telemetry-diagnostic-gallery.json",
        "build-artifacts\\local-model-baseline\\phase36d\\cyber-cricket-telemetry-diagnostic-gallery-smoke.json",
        "coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher",
        "scripts\\visual_smoke_generated_full_auto_m0_demo_bundle.py",
        "scripts\\build_generated_full_auto_variant_gallery.py",
        "scripts\\visual_smoke_generated_full_auto_variant_gallery.py",
        "scripts\\run_generated_provider_full_auto_real_provider_manual_smoke.py",
        "--display-locale zh-CN",
        "http://127.0.0.1:&lt;PORT&gt;/&lt;ENDPOINT&gt;",
        "Open telemetry diagnostic gallery path",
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
        "Copy OpenAI-compatible manual smoke command",
        "Copy Ollama generate manual smoke command",
        "Copy llama.cpp completion manual smoke command",
        "--provider-preset openai-compatible-chat",
        "--provider-preset ollama-generate",
        "--provider-preset llama-cpp-completion",
        "copy_only=true",
        "exec_bound=false",
        "mutation_callback_bound=false",
        "Requires operator action",
        "No process manager",
        "No auto-start model",
        "No retry",
        "No DB write",
        "No real provider",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
        "Requires human review for handoff",
    ),
)
def test_html_includes_m0_demo_card_text(tmp_path: Path, text: str) -> None:
    _run_cli(tmp_path)

    assert text in _html(tmp_path)


def test_static_mock_html_has_no_script_tag(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert "<script" not in _html(tmp_path).casefold()


def test_static_mock_html_has_no_external_js(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    html = _html(tmp_path).casefold()
    assert 'src="http' not in html
    assert "src='http" not in html


def test_static_mock_html_has_no_remote_image(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert "<img" not in _html(tmp_path).casefold()


def test_html_escapes_script_from_fixture_display_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = build_sample_artifact_browser_view_model()
    changed_items = (replace(view.items[0], display_name="<script>alert(1)</script>"), *view.items[1:])
    changed_view = replace(view, items=changed_items)
    monkeypatch.setattr(static_mock, "build_sample_artifact_browser_view_model", lambda: changed_view)

    exit_code, _, _ = _run_cli(tmp_path)

    assert exit_code == 0
    html = _html(tmp_path)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>alert(1)</script>" not in html


def test_html_escapes_img_from_fixture_display_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = build_sample_artifact_browser_view_model()
    changed_items = (replace(view.items[0], display_name='<img src="x">'), *view.items[1:])
    changed_view = replace(view, items=changed_items)
    monkeypatch.setattr(static_mock, "build_sample_artifact_browser_view_model", lambda: changed_view)

    exit_code, _, _ = _run_cli(tmp_path)

    assert exit_code == 0
    html = _html(tmp_path)
    assert "&lt;img src=&quot;x&quot;&gt;" in html
    assert '<img src="x">' not in html


@pytest.mark.parametrize(
    "flag",
    (
        "--sandbox-only-ack",
        "--artifact-only-ack",
        "--non-authoritative-ack",
        "--no-db-write",
        "--no-provider",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ),
)
def test_rejects_missing_required_ack(tmp_path: Path, flag: str) -> None:
    exit_code, _, stderr_text = _run_cli(tmp_path, omit=flag)

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] == "internal_shell_static_mock_missing_ack"


def test_rejects_output_traversal(tmp_path: Path) -> None:
    exit_code, _, stderr_text = _run_cli(tmp_path, output=tmp_path / ".." / "mock.html")

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] == "internal_shell_static_mock_invalid_output"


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
def test_rejects_forbidden_fixture_metadata_markers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    marker: str,
) -> None:
    _patch_view_metadata(monkeypatch, marker)

    exit_code, _, stderr_text = _run_cli(tmp_path)

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] in {
        "internal_shell_static_mock_fixture_invalid",
        "internal_shell_static_mock_fixture_unsafe",
    }


def test_rejects_misleading_production_route_wording(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_view_metadata(monkeypatch, "production UI route enabled")

    exit_code, _, stderr_text = _run_cli(tmp_path)

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] == "internal_shell_static_mock_fixture_unsafe"


def test_rejects_misleading_real_provider_started_wording(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_view_metadata(monkeypatch, "real provider started")

    exit_code, _, stderr_text = _run_cli(tmp_path)

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] == "internal_shell_static_mock_fixture_unsafe"


def test_source_has_no_runtime_service_imports() -> None:
    source = Path("src/coc_runner/cli/ai_sandbox_internal_shell_static_mock.py").read_text(
        encoding="utf-8"
    )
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


def test_source_does_not_read_build_artifacts_at_runtime() -> None:
    source = Path("src/coc_runner/cli/ai_sandbox_internal_shell_static_mock.py").read_text(
        encoding="utf-8"
    )

    assert ".read_text(" not in source
    assert ".iterdir(" not in source
    assert ".glob(" not in source
    assert ".rglob(" not in source


def _patch_view_metadata(monkeypatch: pytest.MonkeyPatch, marker: str) -> None:
    view = build_sample_artifact_browser_view_model()
    changed_items = (replace(view.items[0], metadata={"unsafe": marker}), *view.items[1:])
    changed_view = replace(view, items=changed_items)
    monkeypatch.setattr(static_mock, "build_sample_artifact_browser_view_model", lambda: changed_view)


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
        "artifact-browser",
        "--output",
        str(output or _output_path(tmp_path)),
        "--sandbox-only-ack",
        "--artifact-only-ack",
        "--non-authoritative-ack",
        "--no-db-write",
        "--no-provider",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ]
    if omit is not None:
        args.remove(omit)
    exit_code = run_ai_sandbox_internal_shell_static_mock(
        args,
        stdout=stdout,
        stderr=stderr,
    )
    return exit_code, stdout.getvalue(), stderr.getvalue()


def _output_path(tmp_path: Path) -> Path:
    return tmp_path / "ai-sandbox-internal-shell-mock.html"


def _html(tmp_path: Path) -> str:
    return _output_path(tmp_path).read_text(encoding="utf-8")
