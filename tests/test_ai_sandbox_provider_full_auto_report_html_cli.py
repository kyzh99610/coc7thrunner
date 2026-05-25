from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli.ai_sandbox_provider_full_auto_preview import (
    run_ai_sandbox_provider_full_auto_preview,
)
from coc_runner.cli.ai_sandbox_provider_full_auto_report_html import (
    run_ai_sandbox_provider_full_auto_report_html,
)


PREVIEW_FLAGS = (
    "--mock-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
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
    "--mock-provider-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)


def test_renderer_creates_standalone_html(tmp_path: Path) -> None:
    result = _render_report(tmp_path)

    assert result.code == 0
    assert result.output_path.exists()
    assert result.html.startswith("<!doctype html>")


def test_html_contains_provider_backed_title(tmp_path: Path) -> None:
    assert "Provider-backed full-auto AI Sandbox" in _render_report(tmp_path).html


def test_html_contains_cyber_cricket_preview(tmp_path: Path) -> None:
    assert "Cyber-cricket preview" in _render_report(tmp_path).html


def test_html_contains_sandbox_only(tmp_path: Path) -> None:
    assert "Sandbox only" in _render_report(tmp_path).html


def test_html_contains_mock_provider_only(tmp_path: Path) -> None:
    assert "Mock provider only" in _render_report(tmp_path).html


def test_html_contains_not_authoritative(tmp_path: Path) -> None:
    assert "Not authoritative" in _render_report(tmp_path).html


def test_html_contains_no_db_write(tmp_path: Path) -> None:
    assert "No DB write" in _render_report(tmp_path).html


def test_html_contains_no_real_provider(tmp_path: Path) -> None:
    assert "No real provider" in _render_report(tmp_path).html


def test_html_contains_no_review_enqueue(tmp_path: Path) -> None:
    assert "No review enqueue" in _render_report(tmp_path).html


def test_html_contains_no_canonical_mutation(tmp_path: Path) -> None:
    assert "No canonical mutation" in _render_report(tmp_path).html


def test_html_contains_no_table_loop(tmp_path: Path) -> None:
    assert "No table-loop" in _render_report(tmp_path).html


def test_html_contains_requires_human_review_for_handoff(tmp_path: Path) -> None:
    assert "Requires human review for handoff" in _render_report(tmp_path).html


def test_html_contains_roster(tmp_path: Path) -> None:
    assert "AI KP + AI PL roster" in _render_report(tmp_path).html


def test_html_contains_round_by_round_timeline(tmp_path: Path) -> None:
    assert "round-by-round timeline" in _render_report(tmp_path).html


def test_html_contains_observer_summary(tmp_path: Path) -> None:
    assert "observer summary" in _render_report(tmp_path).html


def test_html_contains_stop_reason_max_rounds_reached(tmp_path: Path) -> None:
    html = _render_report(tmp_path).html

    assert "stop reason" in html
    assert "max_rounds_reached" in html


def test_html_contains_provider_call_count(tmp_path: Path) -> None:
    assert "provider call count" in _render_report(tmp_path).html


def test_html_contains_retry_count_zero(tmp_path: Path) -> None:
    html = _render_report(tmp_path).html

    assert "retry count" in html
    assert ">0</dd>" in html or "`0`" in html


def test_html_contains_run_fingerprint(tmp_path: Path) -> None:
    assert "run fingerprint" in _render_report(tmp_path).html


def test_html_escapes_script_tags(tmp_path: Path) -> None:
    preview = _generate_preview(tmp_path)
    payload = json.loads(preview.json_path.read_text(encoding="utf-8"))
    payload["roster"][0]["display_name"] = "<script>alert(1)</script>"
    preview.json_path.write_text(json.dumps(payload), encoding="utf-8")
    result = _render_report(tmp_path, preview=preview)

    assert "<script>alert(1)</script>" not in result.html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in result.html


def test_html_has_no_external_js(tmp_path: Path) -> None:
    assert "<script" not in _render_report(tmp_path).html.casefold()


def test_html_has_no_remote_img_references(tmp_path: Path) -> None:
    html = _render_report(tmp_path).html.casefold()

    assert "<img" not in html
    assert 'src="http' not in html


@pytest.mark.parametrize("flag", REPORT_FLAGS)
def test_rejects_missing_required_ack(tmp_path: Path, flag: str) -> None:
    result = _render_report(tmp_path, omit=(flag,))

    assert result.code == 2
    assert flag in result.stderr


def test_rejects_output_traversal(tmp_path: Path) -> None:
    result = _render_report(tmp_path, output_path=Path("..") / "unsafe.html")

    assert result.code == 2
    assert "traversal" in result.stderr


def test_rejects_data_coc_runner_db_output(tmp_path: Path) -> None:
    result = _render_report(tmp_path, output_path=tmp_path / "data" / "coc_runner.db")

    assert result.code == 2
    assert "Production DB path" in result.stderr


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "enqueue_review",
        "table_loop",
        "canonical_progression",
    ),
)
def test_rejects_forbidden_marker_in_input(tmp_path: Path, marker: str) -> None:
    preview = _generate_preview(tmp_path)
    payload = json.loads(preview.json_path.read_text(encoding="utf-8"))
    payload["warnings"] = [marker]
    preview.json_path.write_text(json.dumps(payload), encoding="utf-8")
    result = _render_report(tmp_path, preview=preview)

    assert result.code == 2
    assert marker in result.stderr


def test_source_has_no_real_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_provider_full_auto_report_html.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "provider_runtime",
        "shim",
        "model_process",
        "api",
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
        assert forbidden not in import_tokens


class PreviewArtifacts:
    def __init__(self, *, json_path: Path, preview_path: Path, summary_path: Path) -> None:
        self.json_path = json_path
        self.preview_path = preview_path
        self.summary_path = summary_path


class HtmlRenderResult:
    def __init__(
        self,
        *,
        code: int,
        stdout: str,
        stderr: str,
        output_path: Path,
    ) -> None:
        self.code = code
        self.stdout = stdout
        self.stderr = stderr
        self.output_path = output_path
        self.html = output_path.read_text(encoding="utf-8") if output_path.exists() else ""


def _generate_preview(tmp_path: Path) -> PreviewArtifacts:
    output_dir = tmp_path / "phase24b"
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_provider_full_auto_preview(
        [
            "--sample",
            "fog-hotel-provider-full-auto",
            "--players",
            "3",
            "--max-rounds",
            "3",
            "--output-dir",
            str(output_dir),
            *PREVIEW_FLAGS,
        ],
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    payload = json.loads(stdout.getvalue())
    return PreviewArtifacts(
        json_path=Path(payload["json_path"]),
        preview_path=Path(payload["preview_path"]),
        summary_path=Path(payload["summary_path"]),
    )


def _render_report(
    tmp_path: Path,
    *,
    preview: PreviewArtifacts | None = None,
    omit: tuple[str, ...] = (),
    output_path: Path | None = None,
) -> HtmlRenderResult:
    artifacts = preview or _generate_preview(tmp_path)
    target = output_path or tmp_path / "phase24c" / "provider-full-auto-report.html"
    args = [
        "--run-json",
        str(artifacts.json_path),
        "--preview-md",
        str(artifacts.preview_path),
        "--summary-md",
        str(artifacts.summary_path),
        "--output",
        str(target),
        *REPORT_FLAGS,
    ]
    filtered_args = [arg for arg in args if arg not in set(omit)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_provider_full_auto_report_html(
        filtered_args,
        stdout=stdout,
        stderr=stderr,
    )
    return HtmlRenderResult(
        code=code,
        stdout=stdout.getvalue(),
        stderr=stderr.getvalue(),
        output_path=target,
    )
