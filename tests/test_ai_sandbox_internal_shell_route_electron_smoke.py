from __future__ import annotations

import io
import re
import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.main import create_app
from scripts import visual_smoke_internal_shell_route_electron as electron_smoke


TARGET_URL = "http://127.0.0.1:8000/app/internal/ai-sandbox"


def test_preflight_detects_explicit_target_url_support_or_skips_safely() -> None:
    result = electron_smoke.evaluate_preflight(target_url=TARGET_URL)

    assert result.supports_explicit_target_url is True
    assert result.ready is False
    assert result.skipped is True
    assert result.reason == "preflight_not_satisfied"


def test_helper_refuses_non_localhost_target_url() -> None:
    result = electron_smoke.evaluate_preflight(
        target_url="http://example.com/app/internal/ai-sandbox"
    )

    assert result.skipped is True
    assert result.reason == "target_url_must_be_localhost"


def test_helper_refuses_missing_explicit_target_url() -> None:
    result = electron_smoke.evaluate_preflight(target_url="")

    assert result.skipped is True
    assert result.reason == "missing_explicit_target_url"


def test_helper_never_changes_electron_default_route() -> None:
    before = Path("desktop/electron/main.cjs").read_text(encoding="utf-8")

    electron_smoke.evaluate_preflight(target_url=TARGET_URL)

    after = Path("desktop/electron/main.cjs").read_text(encoding="utf-8")
    assert before == after
    assert 'const REACT_SHELL_LIVE_BETA_PATH = "/app/experimental-ai-demo/react-shell";' in after


def test_helper_writes_skip_report_when_preflight_missing(tmp_path: Path) -> None:
    result = electron_smoke.evaluate_preflight(target_url=TARGET_URL)

    report_path = electron_smoke.write_skip_report(tmp_path, result)

    assert report_path.exists()
    text = report_path.read_text(encoding="utf-8")
    assert "preflight_not_satisfied" in text
    assert "electron_default_route_changed: false" in text


def test_source_checks_pass_on_route_html_fixture() -> None:
    result = electron_smoke.scan_route_html_source(_route_html())

    assert result["source_success"] is True
    assert result["missing_required_text"] == []
    assert result["forbidden_marker_hits"] == []
    assert result["misleading_phrase_hits"] == []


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
def test_source_checks_reject_forbidden_marker(marker: str) -> None:
    result = electron_smoke.scan_route_html_source(_route_html() + marker)

    assert result["source_success"] is False
    assert marker in result["forbidden_marker_hits"]


@pytest.mark.parametrize(
    "phrase",
    (
        "production UI route enabled",
        "real provider started",
        "review was enqueued",
        "behavior memory updated",
    ),
)
def test_source_checks_reject_misleading_phrase(phrase: str) -> None:
    result = electron_smoke.scan_route_html_source(_route_html() + phrase)

    assert result["source_success"] is False
    assert phrase in result["misleading_phrase_hits"]


def test_build_smoke_command_uses_explicit_target_url_without_default_route_change(
    tmp_path: Path,
) -> None:
    command = electron_smoke.build_smoke_command(
        target_url=TARGET_URL,
        smoke_json=tmp_path / "smoke.json",
        screenshot_file=tmp_path / "smoke.png",
    )

    assert "--smoke-target-url" in command
    assert TARGET_URL in command
    assert "/app/experimental-ai-demo/react-shell" not in command


def test_helper_cli_writes_skip_report(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = electron_smoke.run(
        ["--target-url", TARGET_URL, "--output-dir", str(tmp_path)],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "preflight_not_satisfied" in stderr.getvalue()
    assert (tmp_path / "ai-sandbox-route-electron-smoke-skip.md").exists()


def test_helper_source_has_no_runtime_service_imports() -> None:
    source = Path("scripts/visual_smoke_internal_shell_route_electron.py").read_text(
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


def _route_html() -> str:
    run_dir = Path("test-artifacts") / f"coc_runner_ai_sandbox_electron_smoke_{uuid4().hex}"
    run_dir.mkdir(parents=True)
    try:
        db_path = run_dir / "coc_runner_test.db"
        app = create_app(
            Settings(
                db_url=f"sqlite:///{db_path.as_posix()}",
                enable_internal_ai_sandbox_shell=True,
            )
        )
        with TestClient(app) as client:
            response = client.get("/app/internal/ai-sandbox")
        assert response.status_code == 200
        return response.text
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
