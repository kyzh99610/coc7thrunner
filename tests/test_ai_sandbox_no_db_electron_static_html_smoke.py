from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pytest

from scripts import visual_smoke_no_db_electron_static_html as static_smoke


def test_helper_passes_safe_static_html_with_skip_screenshot(tmp_path: Path) -> None:
    payload = _run_safe(tmp_path)

    assert payload["success"] is True
    assert payload["source_success"] is True
    assert payload["screenshot_error"] == "skipped"


def test_helper_writes_json_report(tmp_path: Path) -> None:
    payload = _run_safe(tmp_path)

    assert Path(str(payload["json_path"])).exists()


def test_helper_writes_markdown_report(tmp_path: Path) -> None:
    payload = _run_safe(tmp_path)

    assert Path(str(payload["report_path"])).exists()


def test_json_report_marks_smoke_no_db_true(tmp_path: Path) -> None:
    report = _json_report(_run_safe(tmp_path))

    assert report["smoke_no_db"] is True


def test_json_report_marks_smoke_no_service_start_true(tmp_path: Path) -> None:
    report = _json_report(_run_safe(tmp_path))

    assert report["smoke_no_service_start"] is True


def test_json_report_marks_db_created_false(tmp_path: Path) -> None:
    report = _json_report(_run_safe(tmp_path))

    assert report["db_created"] is False


def test_json_report_marks_service_started_false(tmp_path: Path) -> None:
    report = _json_report(_run_safe(tmp_path))

    assert report["service_started"] is False


def test_json_report_marks_electron_default_route_changed_false(tmp_path: Path) -> None:
    report = _json_report(_run_safe(tmp_path))

    assert report["electron_default_route_changed"] is False


def test_rejects_missing_smoke_no_db(tmp_path: Path) -> None:
    exit_code, _, stderr = _run_cli(
        tmp_path,
        include_no_db=False,
        include_no_service=True,
    )

    assert exit_code == 2
    assert "missing_smoke_no_db" in stderr


def test_rejects_missing_smoke_no_service_start(tmp_path: Path) -> None:
    exit_code, _, stderr = _run_cli(
        tmp_path,
        include_no_db=True,
        include_no_service=False,
    )

    assert exit_code == 2
    assert "missing_smoke_no_service_start" in stderr


def test_rejects_missing_target_file(tmp_path: Path) -> None:
    payload = static_smoke.run_no_db_static_html_smoke(
        target_file=tmp_path / "missing.html",
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert payload["validation_error"] == "target_file_missing"


def test_rejects_remote_url_target() -> None:
    assert (
        static_smoke.validate_target_file("https://example.com/mock.html")
        == "target_file_must_be_local_path"
    )


def test_rejects_path_traversal(tmp_path: Path) -> None:
    assert (
        static_smoke.validate_target_file(str(tmp_path / ".." / "mock.html"))
        == "target_file_path_traversal_forbidden"
    )


def test_rejects_data_coc_runner_db() -> None:
    assert (
        static_smoke.validate_target_file("data/coc_runner.db")
        == "target_file_production_db_forbidden"
    )


def test_required_text_checks_pass(tmp_path: Path) -> None:
    payload = _run_safe(tmp_path)

    assert payload["missing_required_text"] == []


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
def test_rejects_forbidden_markers(tmp_path: Path, marker: str) -> None:
    payload = _run_with_extra_text(tmp_path, marker)

    assert payload["source_success"] is False
    assert marker in payload["forbidden_marker_hits"]


@pytest.mark.parametrize(
    "phrase",
    (
        "production UI route enabled",
        "real provider started",
        "review was enqueued",
        "canonical state updated",
        "behavior memory updated",
    ),
)
def test_rejects_misleading_phrases(tmp_path: Path, phrase: str) -> None:
    payload = _run_with_extra_text(tmp_path, phrase)

    assert payload["source_success"] is False
    assert phrase in payload["misleading_phrase_hits"]


def test_skip_screenshot_does_not_require_browser(tmp_path: Path) -> None:
    payload = _run_safe(tmp_path)

    assert payload["screenshot_attempted"] is False
    assert payload["screenshot_captured"] is False


def test_helper_source_has_no_runtime_service_imports() -> None:
    source = Path("scripts/visual_smoke_no_db_electron_static_html.py").read_text(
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


def _run_safe(tmp_path: Path) -> dict[str, object]:
    return static_smoke.run_no_db_static_html_smoke(
        target_file=_write_safe_html(tmp_path),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )


def _run_with_extra_text(tmp_path: Path, extra: str) -> dict[str, object]:
    html_path = _write_safe_html(tmp_path)
    html_path.write_text(
        html_path.read_text(encoding="utf-8") + f"\n<p>{extra}</p>",
        encoding="utf-8",
    )
    return static_smoke.run_no_db_static_html_smoke(
        target_file=html_path,
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )


def _run_cli(
    tmp_path: Path,
    *,
    include_no_db: bool,
    include_no_service: bool,
) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    args = [
        "--target-file",
        str(_write_safe_html(tmp_path)),
        "--output-dir",
        str(tmp_path / "out"),
        "--skip-screenshot",
    ]
    if include_no_db:
        args.append("--smoke-no-db")
    if include_no_service:
        args.append("--smoke-no-service-start")
    exit_code = static_smoke.run(args, stdout=stdout, stderr=stderr)
    return exit_code, stdout.getvalue(), stderr.getvalue()


def _json_report(payload: dict[str, object]) -> dict[str, object]:
    return json.loads(Path(str(payload["json_path"])).read_text(encoding="utf-8"))


def _write_safe_html(tmp_path: Path) -> Path:
    html_path = tmp_path / "ai-sandbox-safe.html"
    html_path.write_text(
        "\n".join(
            (
                "<!doctype html>",
                "<html>",
                "<body>",
                "<h1>AI Sandbox</h1>",
                "<p>Sandbox only</p>",
                "<p>Artifacts only</p>",
                "<p>Not authoritative</p>",
                "<p>No canonical mutation</p>",
                "<p>No DB write</p>",
                "<p>No provider required</p>",
                "<p>No review enqueue</p>",
                "<p>No behavior memory update</p>",
                "<p>Requires human review</p>",
                "<section>Artifact Browser</section>",
                "<p>Disabled until explicit preflight</p>",
                "<p>not DraftAction</p>",
                "<p>not ReviewedAction</p>",
                "</body>",
                "</html>",
            )
        ),
        encoding="utf-8",
    )
    return html_path
