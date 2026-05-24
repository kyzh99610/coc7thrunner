from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from coc_runner.cli.ai_sandbox_discovery_internal_shell_static_mock import (
    run_ai_sandbox_discovery_internal_shell_static_mock,
)
from scripts.visual_smoke_discovery_internal_shell_static_mock import (
    run_visual_smoke,
    scan_html_source,
)


def test_helper_passes_safe_discovery_html_with_skip_screenshot(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert payload["success"] is True
    assert payload["source_success"] is True


def test_helper_writes_json_report(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert Path(str(payload["json_path"])).exists()


def test_helper_writes_markdown_report(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert Path(str(payload["report_path"])).exists()


def test_json_report_marks_success_true(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)
    report = json.loads(Path(str(payload["json_path"])).read_text(encoding="utf-8"))

    assert report["success"] is True


def test_json_report_marks_screenshot_skipped(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)
    report = json.loads(Path(str(payload["json_path"])).read_text(encoding="utf-8"))

    assert report["screenshot_attempted"] is False
    assert report["screenshot_captured"] is False
    assert report["screenshot_error"] == "skipped"


def test_helper_checks_discovery_derived_internal_shell_mock() -> None:
    assert "Discovery-derived internal shell mock" in _safe_required_text()


def test_helper_checks_discovery_only() -> None:
    assert "Discovery only" in _safe_required_text()


def test_helper_checks_no_filesystem_scan() -> None:
    assert "No filesystem scan" in _safe_required_text()


def test_helper_checks_no_db_read() -> None:
    assert "No DB read" in _safe_required_text()


def test_helper_checks_no_db_write() -> None:
    assert "No DB write" in _safe_required_text()


def test_helper_checks_no_provider_required() -> None:
    assert "No provider required" in _safe_required_text()


def test_helper_checks_no_review_enqueue() -> None:
    assert "No review enqueue" in _safe_required_text()


def test_helper_checks_discovery_only_true(tmp_path: Path) -> None:
    assert "discovery_only=true" in _run_safe_smoke(tmp_path)["required_text"]


def test_helper_checks_not_source_of_truth_true(tmp_path: Path) -> None:
    assert "not_source_of_truth=true" in _run_safe_smoke(tmp_path)["required_text"]


def test_helper_checks_no_files_read_true(tmp_path: Path) -> None:
    assert "no_files_read=true" in _run_safe_smoke(tmp_path)["required_text"]


def test_helper_checks_no_db_read_true(tmp_path: Path) -> None:
    assert "no_db_read=true" in _run_safe_smoke(tmp_path)["required_text"]


def test_helper_checks_no_provider_call_true(tmp_path: Path) -> None:
    assert "no_provider_call=true" in _run_safe_smoke(tmp_path)["required_text"]


def test_helper_checks_artifact_browser_section(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert "Artifact Browser" in payload["required_text"]
    assert payload["missing_required_text"] == []


def test_helper_checks_diagnostics_section(tmp_path: Path) -> None:
    payload = _run_safe_smoke(tmp_path)

    assert "Diagnostics / Safety Scan Panel" in payload["required_text"]
    assert payload["source_success"] is True


def test_helper_rejects_missing_required_text(tmp_path: Path) -> None:
    html_path = _write_discovery_html(tmp_path)
    html = html_path.read_text(encoding="utf-8").replace("Discovery-derived internal shell mock", "")

    result = scan_html_source(html)

    assert result["source_success"] is False
    assert "Discovery-derived internal shell mock" in result["missing_required_text"]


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


def test_helper_rejects_production_ui_route_enabled(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "production UI route enabled")


def test_helper_rejects_real_provider_started(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "real provider started")


def test_helper_rejects_review_was_enqueued(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "review was enqueued")


def test_helper_rejects_canonical_state_updated(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "canonical state updated")


def test_helper_rejects_behavior_memory_updated(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "behavior memory updated")


def test_helper_rejects_filesystem_scan_completed(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "filesystem scan completed")


def test_helper_rejects_artifact_runtime_loaded(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "artifact runtime loaded")


def test_helper_rejects_db_read_completed(tmp_path: Path) -> None:
    assert _rejected_misleading(tmp_path, "DB read completed")


def test_helper_source_has_no_filesystem_directory_scan_calls() -> None:
    source = Path("scripts/visual_smoke_discovery_internal_shell_static_mock.py").read_text(
        encoding="utf-8"
    )

    for forbidden in (".glob", ".rglob", "os.listdir", ".iterdir", "scandir"):
        assert forbidden not in source


def test_helper_source_has_no_runtime_service_imports() -> None:
    source = Path("scripts/visual_smoke_discovery_internal_shell_static_mock.py").read_text(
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


def _safe_required_text() -> list[str]:
    return list(scan_html_source(_MINIMAL_SAFE_HTML)["required_text"])


def _run_safe_smoke(tmp_path: Path) -> dict[str, object]:
    return run_visual_smoke(
        html_path=_write_discovery_html(tmp_path),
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
    html_path = _write_discovery_html(tmp_path)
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


def _write_discovery_html(tmp_path: Path) -> Path:
    safe_dir = tmp_path.parent / f"safe-discovery-mock-{_stable_suffix(tmp_path)}"
    output = safe_dir / "ai-sandbox-discovery-internal-shell-mock.html"
    exit_code = run_ai_sandbox_discovery_internal_shell_static_mock(
        [
            "--sample",
            "discovery-browser",
            "--output",
            str(output),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--discovery-only-ack",
            "--non-authoritative-ack",
            "--no-filesystem-scan",
            "--no-db-read",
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


_MINIMAL_SAFE_HTML = """
AI Sandbox
Discovery-derived internal shell mock
Sandbox only
Artifacts only
Discovery only
Not authoritative
No canonical mutation
No filesystem scan
No DB read
No DB write
No provider required
No review enqueue
No behavior memory update
Requires human review
Artifact Browser
Run Launcher Placeholder
Run History / Replay Placeholder
Observer Report Viewer Placeholder
Review Handoff Viewer Placeholder
Diagnostics / Safety Scan Panel
Disabled until explicit preflight
not DraftAction
not ReviewedAction
discovery_only=true
not_source_of_truth=true
no_files_read=true
no_db_read=true
no_provider_call=true
source root count
candidate count
manifest candidate count
adapter fingerprint
browser view fingerprint
internal shell props fingerprint
"""
