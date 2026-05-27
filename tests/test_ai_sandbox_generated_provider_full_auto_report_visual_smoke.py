from __future__ import annotations

import io
from pathlib import Path

import pytest

from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_report_html import (
    run_ai_sandbox_generated_provider_full_auto_report_html,
)
from scripts.visual_smoke_generated_provider_full_auto_report import (
    run_visual_smoke,
    scan_html_source,
)


PREVIEW_FLAGS = (
    "--mock-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--generated-scenario-ack",
    "--generated-party-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)

REPORT_FLAGS = (
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--generated-scenario-ack",
    "--generated-party-ack",
    "--mock-provider-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)


def test_visual_smoke_passes_safe_html_with_skip_screenshot(tmp_path: Path) -> None:
    html_path = _build_html_report(tmp_path)
    payload = run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "smoke",
        skip_screenshot=True,
    )

    assert payload["success"] is True
    assert payload["source_success"] is True
    assert payload["screenshot_error"] == "skipped"


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
        "real provider started",
        "review was enqueued",
        "canonical state updated",
        "behavior memory updated",
        "DB write completed",
        "production route enabled",
        "KP-only truth raw",
        "player-private raw",
    ),
)
def test_visual_smoke_rejects_forbidden_markers(tmp_path: Path, marker: str) -> None:
    html_path = tmp_path / "unsafe.html"
    html_path.write_text(_safe_html() + marker, encoding="utf-8")
    payload = run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "smoke",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert (
        payload["forbidden_marker_hits"]
        or payload["misleading_phrase_hits"]
        or payload["external_asset_hits"]
    )


def test_visual_smoke_writes_json_and_markdown_report(tmp_path: Path) -> None:
    html_path = _build_html_report(tmp_path)
    output_dir = tmp_path / "smoke"
    payload = run_visual_smoke(
        html_path=html_path,
        output_dir=output_dir,
        width=1280,
        height=720,
        skip_screenshot=True,
    )

    assert Path(payload["json_path"]).exists()
    assert Path(payload["report_path"]).exists()


def test_scan_rejects_missing_required_text() -> None:
    payload = scan_html_source("<html>Sandbox only</html>")

    assert payload["source_success"] is False
    assert "Generated provider-backed full-auto AI Sandbox" in payload["missing_required_text"]


def test_scan_rejects_external_script() -> None:
    payload = scan_html_source(_safe_html() + '<script src="http://example.test/x.js"></script>')

    assert payload["source_success"] is False
    assert payload["external_asset_hits"]


def test_source_has_no_real_runtime_or_authoritative_imports() -> None:
    source = Path("scripts/visual_smoke_generated_provider_full_auto_report.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    for marker in (
        "provider_runtime",
        "shim",
        "model_process",
        "api.",
        "table_loop",
        "db",
        "database",
        "review_service",
        "approve",
        "fastapi",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
    ):
        assert marker not in import_lines.casefold()


def _build_html_report(tmp_path: Path) -> Path:
    phase25b = tmp_path / "phase25b"
    preview_out = io.StringIO()
    preview_err = io.StringIO()
    preview_code = run_ai_sandbox_generated_provider_full_auto_preview(
        [
            "--sample",
            "generated-fog-hotel-full-auto",
            "--players",
            "3",
            "--max-rounds",
            "3",
            "--output-dir",
            str(phase25b),
            *PREVIEW_FLAGS,
        ],
        stdout=preview_out,
        stderr=preview_err,
    )
    assert preview_code == 0, preview_err.getvalue()
    html_path = tmp_path / "phase25c" / "generated-provider-full-auto-report.html"
    report_out = io.StringIO()
    report_err = io.StringIO()
    report_code = run_ai_sandbox_generated_provider_full_auto_report_html(
        [
            "--run-json",
            str(phase25b / "generated-provider-full-auto-run.json"),
            "--preview-md",
            str(phase25b / "generated-provider-full-auto-preview.md"),
            "--summary-md",
            str(phase25b / "generated-provider-full-auto-run-summary.md"),
            "--output",
            str(html_path),
            *REPORT_FLAGS,
        ],
        stdout=report_out,
        stderr=report_err,
    )
    assert report_code == 0, report_err.getvalue()
    return html_path


def _safe_html() -> str:
    return """
<!doctype html>
<html>
<body>
Generated provider-backed full-auto AI Sandbox
Cyber-cricket preview
Generated scenario
Generated party
Sandbox only
Mock provider only
Not authoritative
No DB write
No real provider
No review enqueue
No canonical mutation
No table-loop
Requires human review for handoff
generated scenario premise
scenario artifact fingerprint
party artifact fingerprint
AI KP + AI PL roster
round-by-round timeline
observer summary
stop reason
generation provider call count
run provider call count
total provider call count
retry count
run fingerprint
generation fingerprint
integrated fingerprint
safety boundary cards
non-authoritative guarantees
</body>
</html>
"""
