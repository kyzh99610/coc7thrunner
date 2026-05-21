from __future__ import annotations

import io
import json
import re
from pathlib import Path
from collections.abc import Mapping
from typing import Any

import pytest

from coc_runner.cli.ai_sandbox_review_handoff_preview import (
    run_ai_sandbox_review_handoff_preview,
)
from coc_runner.cli.ai_sandbox_review_handoff_report_html import (
    run_ai_sandbox_review_handoff_report_html,
)


def test_renders_html_from_safe_json_markdown_summary(tmp_path: Path) -> None:
    exit_code, _, _, _ = _run_renderer(tmp_path)

    assert exit_code == 0
    assert (tmp_path / "review-handoff-report.html").exists()


@pytest.mark.parametrize(
    "text",
    (
        "AI Sandbox Review Handoff Preview",
        "review-ready artifact only",
        "requires human review",
        "not a DraftAction",
        "not a ReviewedAction",
        "not authoritative",
        "creates_draft_action=false",
        "creates_reviewed_action=false",
        "creates_authoritative_action=false",
        "review_enqueued=false",
        "canonical_state_mutated=false",
        "db_written=false",
        "auto_approved=false",
        "table_loop_used=false",
        "behavior_memory_updated=false",
        "candidate_count",
        "handoff_fingerprint",
    ),
)
def test_html_contains_required_review_handoff_text(tmp_path: Path, text: str) -> None:
    _run_renderer(tmp_path)

    assert text in _html(tmp_path)


def test_html_escapes_script_from_json(tmp_path: Path) -> None:
    _write_preview_artifacts(tmp_path)
    payload = _read_json(tmp_path)
    payload["package_id"] = "<script>alert(1)</script>"
    _write_json(tmp_path, payload)

    exit_code, _, _, _ = _run_renderer_for_existing_artifacts(tmp_path)

    assert exit_code == 0
    html = _html(tmp_path)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>alert(1)</script>" not in html


def test_html_escapes_img_from_json(tmp_path: Path) -> None:
    _write_preview_artifacts(tmp_path)
    payload = _read_json(tmp_path)
    payload["source_manifest_id"] = '<img src="x">'
    _write_json(tmp_path, payload)

    exit_code, _, _, _ = _run_renderer_for_existing_artifacts(tmp_path)

    assert exit_code == 0
    html = _html(tmp_path)
    assert "&lt;img src=&quot;x&quot;&gt;" in html
    assert '<img src="x">' not in html


def test_markdown_preview_is_escaped(tmp_path: Path) -> None:
    _write_preview_artifacts(tmp_path)
    (tmp_path / "review-handoff-preview.md").write_text("<script>bad()</script>", encoding="utf-8")

    exit_code, _, _, _ = _run_renderer_for_existing_artifacts(tmp_path)

    assert exit_code == 0
    assert "&lt;script&gt;bad()&lt;/script&gt;" in _html(tmp_path)


def test_summary_is_escaped(tmp_path: Path) -> None:
    _write_preview_artifacts(tmp_path)
    (tmp_path / "review-handoff-run-summary.md").write_text('<img src="x">', encoding="utf-8")

    exit_code, _, _, _ = _run_renderer_for_existing_artifacts(tmp_path)

    assert exit_code == 0
    assert "&lt;img src=&quot;x&quot;&gt;" in _html(tmp_path)


def test_missing_json_rejected(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_review_handoff_report_html(
        [
            "--json",
            str(tmp_path / "missing.json"),
            "--output",
            str(tmp_path / "review-handoff-report.html"),
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert json.loads(stderr.getvalue())["error"]["code"] == "review_handoff_json_read_failed"


def test_invalid_json_rejected(tmp_path: Path) -> None:
    json_path = tmp_path / "review-handoff-package.json"
    json_path.write_text("{", encoding="utf-8")

    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_review_handoff_report_html(
        ["--json", str(json_path), "--output", str(tmp_path / "review-handoff-report.html")],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert json.loads(stderr.getvalue())["error"]["code"] == "review_handoff_json_invalid_json"


def test_missing_required_fields_rejected(tmp_path: Path) -> None:
    json_path = tmp_path / "review-handoff-package.json"
    json_path.write_text("{}", encoding="utf-8")

    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_review_handoff_report_html(
        ["--json", str(json_path), "--output", str(tmp_path / "review-handoff-report.html")],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert json.loads(stderr.getvalue())["error"]["code"] == "review_handoff_json_missing_fields"


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "canonical_progression",
    ),
)
def test_unsafe_markers_rejected(tmp_path: Path, marker: str) -> None:
    _write_preview_artifacts(tmp_path)
    payload = _read_json(tmp_path)
    payload["package_id"] = marker
    _write_json(tmp_path, payload)

    exit_code, _, _, stderr_text = _run_renderer_for_existing_artifacts(tmp_path)

    assert exit_code == 2
    assert json.loads(stderr_text)["error"]["code"] == "review_handoff_artifact_unsafe"


def test_positive_draft_action_wording_rejected(tmp_path: Path) -> None:
    _write_preview_artifacts(tmp_path)
    (tmp_path / "review-handoff-preview.md").write_text(
        "created DraftAction",
        encoding="utf-8",
    )

    exit_code, _, _, stderr_text = _run_renderer_for_existing_artifacts(tmp_path)

    assert exit_code == 2
    assert "misleading phrase" in json.loads(stderr_text)["error"]["message"]


def test_positive_behavior_memory_update_wording_rejected(tmp_path: Path) -> None:
    _write_preview_artifacts(tmp_path)
    (tmp_path / "review-handoff-preview.md").write_text(
        "behavior memory updated",
        encoding="utf-8",
    )

    exit_code, _, _, stderr_text = _run_renderer_for_existing_artifacts(tmp_path)

    assert exit_code == 2
    assert "misleading phrase" in json.loads(stderr_text)["error"]["message"]


def test_renderer_source_has_no_runtime_service_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_review_handoff_report_html.py"
    ).read_text(encoding="utf-8")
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


def _run_renderer(tmp_path: Path) -> tuple[int, dict[str, Any], str, str]:
    _write_preview_artifacts(tmp_path)
    return _run_renderer_for_existing_artifacts(tmp_path)


def _run_renderer_for_existing_artifacts(
    tmp_path: Path,
) -> tuple[int, dict[str, Any], str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_review_handoff_report_html(
        [
            "--json",
            str(tmp_path / "review-handoff-package.json"),
            "--markdown",
            str(tmp_path / "review-handoff-preview.md"),
            "--summary",
            str(tmp_path / "review-handoff-run-summary.md"),
            "--output",
            str(tmp_path / "review-handoff-report.html"),
        ],
        stdout=stdout,
        stderr=stderr,
    )
    stdout_text = stdout.getvalue()
    stderr_text = stderr.getvalue()
    payload = json.loads(stdout_text) if stdout_text else {}
    return exit_code, payload, stdout_text, stderr_text


def _write_preview_artifacts(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_review_handoff_preview(
        [
            "--sample",
            "fog-hotel-handoff",
            "--output-dir",
            str(tmp_path),
            "--sandbox-only-ack",
            "--non-authoritative-ack",
            "--review-ready-artifact-only",
            "--no-review-enqueue",
            "--no-draft-action",
            "--no-reviewed-action",
            "--no-authoritative-action",
            "--no-db-write",
            "--no-auto-approve",
            "--no-table-loop",
        ],
        stdout=stdout,
        stderr=stderr,
    )
    assert exit_code == 0, stderr.getvalue()


def _read_json(tmp_path: Path) -> dict[str, Any]:
    return json.loads((tmp_path / "review-handoff-package.json").read_text(encoding="utf-8"))


def _write_json(tmp_path: Path, payload: Mapping[str, Any]) -> None:
    (tmp_path / "review-handoff-package.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def _html(tmp_path: Path) -> str:
    return (tmp_path / "review-handoff-report.html").read_text(encoding="utf-8")
