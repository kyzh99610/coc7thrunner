from __future__ import annotations

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.main import create_app


ROUTE_PATH = "/app/internal/ai-sandbox"
ROUTE_SOURCE = Path("src/coc_runner/api/routes/ai_sandbox_internal_shell.py")


def test_route_disabled_by_default(client: TestClient) -> None:
    response = client.get(ROUTE_PATH)

    assert response.status_code == 404


def test_internal_flag_defaults_to_false() -> None:
    assert Settings().enable_internal_ai_sandbox_shell is False


def test_disabled_route_does_not_build_fixture(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import coc_runner.api.routes.ai_sandbox_internal_shell as route_module

    def fail_if_called() -> object:
        raise AssertionError("fixture builder should not run while disabled")

    monkeypatch.setattr(route_module, "build_sample_artifact_browser_view_model", fail_if_called)

    response = client.get(ROUTE_PATH)

    assert response.status_code == 404


def test_route_enabled_only_with_explicit_flag() -> None:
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
        "Disabled until explicit preflight",
        "not DraftAction",
        "not ReviewedAction",
        "Artifact Browser",
        "Run Launcher Placeholder",
        "Run History / Replay Placeholder",
        "Observer Report Viewer Placeholder",
        "Review Handoff Viewer Placeholder",
        "Diagnostics / Safety Scan Panel",
    ),
)
def test_enabled_html_contains_required_boundary_text(text: str) -> None:
    html = _enabled_html()

    assert text in html


def test_route_has_no_post_endpoint() -> None:
    app = create_app(Settings(enable_internal_ai_sandbox_shell=True))
    matching_routes = [
        route for route in app.routes if getattr(route, "path", None) == ROUTE_PATH
    ]

    assert matching_routes
    assert all("POST" not in getattr(route, "methods", set()) for route in matching_routes)


def test_route_source_has_no_file_read_or_discovery() -> None:
    source = _route_source()

    forbidden = (
        "build-artifacts",
        "open(",
        "Path(...).read",
        "os.listdir",
        "glob",
    )
    for marker in forbidden:
        assert marker not in source


def test_route_source_has_no_db_or_session_service_imports() -> None:
    source = _route_source()

    for marker in ("SessionService", "session_service", "repository", "repositories"):
        assert marker not in source


def test_route_source_has_no_provider_shim_or_model_imports() -> None:
    source = _route_source()

    for marker in ("local_llm", "provider", "shim", "model_process"):
        assert marker not in source


def test_route_source_has_no_action_execution_imports() -> None:
    source = _route_source()

    for marker in ("review", "approve", "authoritative", "DraftAction", "ReviewedAction"):
        assert marker not in source


def test_route_source_has_no_table_loop_imports() -> None:
    source = _route_source()

    assert "table_loop" not in source


def test_route_source_has_no_production_db_path() -> None:
    assert "data/coc_runner.db" not in _route_source()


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
        "production UI route enabled",
        "real provider started",
        "review was enqueued",
        "behavior memory updated",
    ),
)
def test_enabled_html_excludes_forbidden_or_misleading_text(marker: str) -> None:
    html = _enabled_html()

    assert marker not in html


def _enabled_html() -> str:
    with _client(enable_shell=True) as client:
        response = client.get(ROUTE_PATH)
    assert response.status_code == 200
    return response.text


@contextmanager
def _client(*, enable_shell: bool) -> Iterator[TestClient]:
    base_dir = Path("test-artifacts")
    base_dir.mkdir(exist_ok=True)
    run_dir = base_dir / f"coc_runner_ai_sandbox_shell_{uuid4().hex}"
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
