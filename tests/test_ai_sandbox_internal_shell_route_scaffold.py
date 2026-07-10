from __future__ import annotations

import ast
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.main import create_app


ROUTE_PATH = "/app/internal/ai-sandbox"
ROUTE_SOURCE = Path("src/coc_runner/api/routes/ai_sandbox_internal_shell.py")
PROVIDER_IMPORT_MARKERS = ("local_llm", "provider", "shim", "model_process")
ACTION_IMPORT_MARKERS = (
    "review",
    "approve",
    "authoritative",
    "draftaction",
    "reviewedaction",
)
PROVIDER_EXECUTABLE_MARKERS = (
    "provider_runtime",
    "local_llm",
    "model_process",
    "shim",
)
ACTION_EXECUTABLE_MARKERS = (
    "review_service",
    "enqueue_review",
    "approve_action",
    "authoritative_apply",
    "draftaction",
    "reviewedaction",
)


@dataclass(frozen=True)
class SourceScanFinding:
    kind: str
    name: str
    line: int
    column: int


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
    findings = _find_prohibited_source_usage(
        _route_source(),
        import_markers=PROVIDER_IMPORT_MARKERS,
        executable_markers=PROVIDER_EXECUTABLE_MARKERS,
    )

    assert findings == [], _format_findings(findings)


def test_route_source_has_no_action_execution_imports() -> None:
    findings = _find_prohibited_source_usage(
        _route_source(),
        import_markers=ACTION_IMPORT_MARKERS,
        executable_markers=ACTION_EXECUTABLE_MARKERS,
    )

    assert findings == [], _format_findings(findings)


@pytest.mark.parametrize(
    "source",
    (
        'message = "provider is disabled"',
        'html = "<p>需要 Keeper review</p>"',
        "provider_call_allowed_now = False",
        "review_enqueued = False",
        'message = "manual review required"',
        'metadata = {"provider": "disabled"}',
        'def render():\n    message = "provider unavailable"\n    return message',
        'template = """provider disabled; manual review required"""',
    ),
)
def test_syntax_aware_source_scan_allows_display_copy(source: str) -> None:
    assert _find_prohibited_source_usage(source) == []


@pytest.mark.parametrize(
    "source",
    (
        "import prohibited_provider_module",
        "from prohibited_provider_module import X",
        (
            "import importlib\n"
            'module = importlib.import_module("prohibited_provider_module")'
        ),
        'module = __import__("prohibited_provider_module")',
        "call_provider_runtime()",
        "import prohibited_provider_module as provider_backend",
        "from prohibited_provider_module import (\n    X,\n    Y,\n)",
        "def load():\n    import prohibited_provider_module",
        "provider_runtime.generate()",
        "import review_service",
        "from review_service import approve_action",
        "enqueue_review()",
        "approve_action()",
        "DraftAction()",
        "ReviewedAction()",
    ),
)
def test_syntax_aware_source_scan_rejects_prohibited_code(source: str) -> None:
    assert _find_prohibited_source_usage(source)


def test_syntax_aware_source_scan_fails_closed_for_invalid_python() -> None:
    findings = _find_prohibited_source_usage("def broken(:\n")

    assert findings
    assert findings[0].kind == "parse_error"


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


def _find_prohibited_source_usage(
    source: str,
    *,
    import_markers: tuple[str, ...] = (
        *PROVIDER_IMPORT_MARKERS,
        *ACTION_IMPORT_MARKERS,
    ),
    executable_markers: tuple[str, ...] = (
        *PROVIDER_EXECUTABLE_MARKERS,
        *ACTION_EXECUTABLE_MARKERS,
    ),
) -> list[SourceScanFinding]:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [
            SourceScanFinding(
                kind="parse_error",
                name=exc.msg,
                line=exc.lineno or 0,
                column=exc.offset or 0,
            )
        ]

    findings: list[SourceScanFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _contains_marker(alias.name, import_markers):
                    findings.append(_finding("import", alias.name, node))
        elif isinstance(node, ast.ImportFrom):
            module_name = node.module or ""
            if _contains_marker(module_name, import_markers):
                findings.append(_finding("from_import", module_name, node))
            for alias in node.names:
                if _contains_marker(alias.name, import_markers):
                    qualified_name = f"{module_name}.{alias.name}".strip(".")
                    findings.append(_finding("from_import_symbol", qualified_name, node))
        elif isinstance(node, ast.Call):
            callable_name = _dotted_name(node.func)
            dynamic_finding = _dynamic_import_finding(
                node,
                callable_name=callable_name,
                import_markers=import_markers,
            )
            if dynamic_finding is not None:
                findings.append(dynamic_finding)
            if _contains_marker(callable_name, executable_markers):
                findings.append(_finding("executable_reference", callable_name, node))
    return findings


def _dynamic_import_finding(
    node: ast.Call,
    *,
    callable_name: str,
    import_markers: tuple[str, ...],
) -> SourceScanFinding | None:
    if callable_name not in {"importlib.import_module", "__import__"}:
        return None
    if not node.args:
        return _finding("dynamic_import_unresolved", callable_name, node)
    module_arg = node.args[0]
    if not isinstance(module_arg, ast.Constant) or not isinstance(module_arg.value, str):
        return _finding("dynamic_import_unresolved", callable_name, node)
    if _contains_marker(module_arg.value, import_markers):
        return _finding("dynamic_import", module_arg.value, node)
    return None


def _dotted_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _contains_marker(value: str, markers: tuple[str, ...]) -> bool:
    normalized = value.casefold()
    return any(marker.casefold() in normalized for marker in markers)


def _finding(kind: str, name: str, node: ast.AST) -> SourceScanFinding:
    return SourceScanFinding(
        kind=kind,
        name=name,
        line=getattr(node, "lineno", 0),
        column=getattr(node, "col_offset", 0),
    )


def _format_findings(findings: list[SourceScanFinding]) -> str:
    return "; ".join(
        f"{finding.kind}:{finding.name}@{finding.line}:{finding.column}"
        for finding in findings
    )
