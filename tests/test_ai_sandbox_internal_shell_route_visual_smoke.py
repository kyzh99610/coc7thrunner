from __future__ import annotations

import re
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.main import create_app
from scripts.visual_smoke_internal_shell_static_mock import (
    FORBIDDEN_MARKERS,
    MISLEADING_PHRASES,
    REQUIRED_TEXT_CHECKS,
)


ROUTE_PATH = "/app/internal/ai-sandbox"
ROUTE_SOURCE = Path("src/coc_runner/api/routes/ai_sandbox_internal_shell.py")


def test_route_disabled_by_default_returns_404(client: TestClient) -> None:
    response = client.get(ROUTE_PATH)

    assert response.status_code == 404


def test_route_enabled_returns_html() -> None:
    with _client(enable_shell=True) as client:
        response = client.get(ROUTE_PATH)

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.parametrize(
    "text",
    (
        "AI Sandbox",
        "Sandbox only",
        "Artifacts only",
        "Not authoritative",
        "No canonical mutation",
        "No DB write",
        "No provider required",
        "No review enqueue",
        "No behavior memory update",
        "Requires human review",
        "Available Sandbox Modes",
        "Artifact Browser",
        "Run Launcher Placeholder",
        "Run History / Replay Placeholder",
        "Observer Report Viewer Placeholder",
        "Review Handoff Viewer Placeholder",
        "Diagnostics / Safety Scan Panel",
        "Disabled until explicit preflight",
        "not DraftAction",
        "not ReviewedAction",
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
        "Mock provider only",
        "Artifact-only",
        "No real provider",
        "Requires human review for handoff",
        "Open local file",
        "Run real provider",
        "Enqueue review",
        "Apply canonical mutation",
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
    ),
)
def test_enabled_route_html_contains_required_text(text: str) -> None:
    assert text in _enabled_html()


def test_route_source_checks_match_static_mock_required_texts() -> None:
    html = _enabled_html()
    missing = [
        label
        for label, variants in REQUIRED_TEXT_CHECKS.items()
        if not any(variant in html for variant in variants)
    ]

    assert missing == []


@pytest.mark.parametrize("marker", FORBIDDEN_MARKERS)
def test_enabled_route_html_excludes_forbidden_markers(marker: str) -> None:
    assert marker not in _enabled_html()


@pytest.mark.parametrize(
    "phrase",
    (
        *MISLEADING_PHRASES,
        "canonical state updated",
    ),
)
def test_enabled_route_html_excludes_misleading_wording(phrase: str) -> None:
    assert phrase not in _enabled_html()


def test_route_output_has_no_script_tag() -> None:
    assert "<script" not in _enabled_html().casefold()


def test_route_output_has_no_img_tag() -> None:
    assert "<img" not in _enabled_html().casefold()


def test_route_output_has_no_remote_asset_reference() -> None:
    html = _enabled_html().casefold()

    assert 'src="http' not in html
    assert "src='http" not in html
    assert 'href="http' not in html
    assert "href='http" not in html


def test_route_source_import_scan_has_no_runtime_coupling() -> None:
    import_lines = "\n".join(
        line
        for line in _route_source().splitlines()
        if line.startswith(("import ", "from "))
    ).casefold()
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines))

    for forbidden in (
        "sessionservice",
        "session_service",
        "repository",
        "repositories",
        "local_llm",
        "provider",
        "shim",
        "model_process",
        "db",
        "database",
        "review",
        "approve",
        "authoritative",
        "table_loop",
    ):
        assert forbidden not in import_tokens


def test_route_source_has_no_file_read_or_file_discovery() -> None:
    source = _route_source()

    for marker in (
        "build-artifacts",
        "open(",
        "Path(...).read",
        "os.listdir",
        "glob",
    ):
        assert marker not in source


def test_route_has_no_post_endpoint() -> None:
    app = create_app(Settings(enable_internal_ai_sandbox_shell=True))
    matching_routes = [
        route for route in app.routes if getattr(route, "path", None) == ROUTE_PATH
    ]

    assert matching_routes
    assert all("POST" not in getattr(route, "methods", set()) for route in matching_routes)


def _enabled_html() -> str:
    with _client(enable_shell=True) as client:
        response = client.get(ROUTE_PATH)
    assert response.status_code == 200
    return response.text


@contextmanager
def _client(*, enable_shell: bool) -> Iterator[TestClient]:
    base_dir = Path("test-artifacts")
    base_dir.mkdir(exist_ok=True)
    run_dir = base_dir / f"coc_runner_ai_sandbox_route_smoke_{uuid4().hex}"
    run_dir.mkdir()
    db_path = run_dir / "coc_runner_test.db"
    app = create_app(
        Settings(
            db_url=f"sqlite:///{db_path.as_posix()}",
            enable_internal_ai_sandbox_shell=enable_shell,
        )
    )
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def _route_source() -> str:
    return ROUTE_SOURCE.read_text(encoding="utf-8")
