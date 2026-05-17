from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli import ai_sandbox_provider_backed_one_round_report_html
from coc_runner.cli.ai_sandbox_provider_backed_one_round_report_html import (
    run_ai_sandbox_provider_backed_one_round_report_html,
)


def _safe_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "ok": True,
        "run_id": "provider-one-round-preview-001",
        "scenario_id": "scenario-fog-hotel-provider-one-round",
        "party_id": "party-fog-hotel-provider-one-round",
        "sample": "fog-hotel-provider-one-round",
        "scripted_stop": "none",
        "actor_call_order": ["keeper", "investigator-1", "investigator-2"],
        "provider_called_count": 3,
        "timeline_event_count": 3,
        "memory_entry_count": 3,
        "consequence_count": 3,
        "stop_reason": "max_rounds_reached",
        "final_state_fingerprint": "fp-provider-final-state",
        "observer_report_id": "observer-report-provider-one-round-preview-001-1",
        "observer_report_fingerprint": "fp-provider-observer-report",
        "run_history_snapshot_id": "run-history-provider-one-round-preview-001-1",
        "provider_backed_shape": True,
        "mocked_provider": True,
        "real_provider_called": False,
        "one_round_only": True,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "requires_human_review_for_handoff": True,
        "db_written": False,
        "process_manager_used": False,
        "retry_used": False,
        "auto_approved": False,
        "table_loop_used": False,
        "review_enqueued": False,
        "raw_provider_body_persisted": False,
        "artifact_only": True,
        "synthetic_sandbox_state": True,
        "no_real_provider": True,
        "no_model_call": True,
        "no_db_write": True,
        "no_process_manager": True,
        "no_retry": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "no_review_enqueue": True,
        "warnings": [],
        "actor_outputs": [],
    }
    payload.update(overrides)
    return payload


def _write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _run(
    tmp_path: Path,
    payload: dict[str, Any] | None = None,
    *,
    markdown_text: str | None = (
        "Provider-backed one-round sandbox preview\n"
        "mocked provider outputs\n"
        "1 AI KP + 2 AI PL"
    ),
    summary_text: str | None = "Provider-backed one-round run summary\nSafety scan result: passed.",
) -> tuple[int, Path, str, str]:
    json_path = _write_json(tmp_path / "provider-one-round-run.json", payload or _safe_payload())
    markdown_path = tmp_path / "provider-one-round-preview.md"
    summary_path = tmp_path / "provider-one-round-run-summary.md"
    if markdown_text is not None:
        markdown_path.write_text(markdown_text, encoding="utf-8")
    if summary_text is not None:
        summary_path.write_text(summary_text, encoding="utf-8")
    output_path = tmp_path / "provider-one-round-report.html"
    stdout = io.StringIO()
    stderr = io.StringIO()
    argv = [
        "--json",
        str(json_path),
        "--output",
        str(output_path),
    ]
    if markdown_text is not None:
        argv.extend(["--markdown", str(markdown_path)])
    if summary_text is not None:
        argv.extend(["--summary", str(summary_path)])
    exit_code = run_ai_sandbox_provider_backed_one_round_report_html(
        argv,
        stdout=stdout,
        stderr=stderr,
    )
    return exit_code, output_path, stdout.getvalue(), stderr.getvalue()


def _html(output_path: Path) -> str:
    return output_path.read_text(encoding="utf-8")


def test_renders_html_from_safe_json_markdown_and_summary(tmp_path: Path) -> None:
    exit_code, output_path, stdout, stderr = _run(tmp_path)

    assert exit_code == 0
    assert stderr == ""
    assert json.loads(stdout)["ok"] is True
    assert output_path.exists()
    assert "<!doctype html>" in _html(output_path)


@pytest.mark.parametrize(
    "required_text",
    (
        "AI Sandbox Provider-Backed One-Round Preview",
        "mocked provider outputs",
        "provider-backed shape",
        "fake scenario / fake party",
        "1 AI KP + 2 AI PL",
        "one round",
        "actor call order",
        "provider_called_count",
        "stop reason",
        "canonical_state_mutated=false",
        "requires human review",
        "raw provider body never persisted",
        "no DB write",
        "no real provider",
        "no process manager",
        "no retry",
        "no auto approve",
        "no table-loop",
    ),
)
def test_html_contains_required_boundary_text(
    tmp_path: Path,
    required_text: str,
) -> None:
    _, output_path, _, _ = _run(tmp_path)

    assert required_text in _html(output_path)


@pytest.mark.parametrize(
    "required_text",
    (
        "real-provider mode",
        "actual HTTP transport",
        "test HTTP server",
        "not real provider success",
        "raw_provider_body_persisted=false",
        "production provider called=false",
    ),
)
def test_html_contains_real_mode_fake_server_boundary_text(
    tmp_path: Path,
    required_text: str,
) -> None:
    payload = _safe_payload(
        mocked_provider=False,
        real_provider_mode=True,
        actual_http_transport=True,
        test_http_server=True,
        controlled_test_transport=True,
        real_provider_called=True,
        no_real_provider=False,
    )

    _, output_path, stdout, _ = _run(
        tmp_path,
        payload,
        markdown_text=(
            "Provider-backed one-round sandbox preview\n"
            "real-provider mode\n"
            "actual HTTP transport\n"
            "test HTTP server\n"
            "not real provider success"
        ),
        summary_text=(
            "Provider-backed one-round run summary\n"
            "production_provider_called=false\n"
            "raw_provider_body_persisted=false"
        ),
    )

    assert required_text in _html(output_path)
    assert json.loads(stdout)["real_provider_called"] is True


def test_html_escapes_script_in_dynamic_json(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(
        tmp_path,
        _safe_payload(run_id="<script>alert(1)</script>"),
    )

    html = _html(output_path)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_html_escapes_img_in_dynamic_json(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(
        tmp_path,
        _safe_payload(scenario_id='<img src=x onerror="alert(1)">'),
    )

    html = _html(output_path)
    assert '<img src=x onerror="alert(1)">' not in html
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html


def test_markdown_preview_is_escaped(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(
        tmp_path,
        markdown_text="# Preview\n<b>bold</b>\n<script>alert(1)</script>",
    )

    html = _html(output_path)
    assert "<b>bold</b>" not in html
    assert "<script>alert(1)</script>" not in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_summary_is_escaped(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(
        tmp_path,
        summary_text="# Summary\n<img src=x>\n<script>alert(1)</script>",
    )

    html = _html(output_path)
    assert "<img src=x>" not in html
    assert "<script>alert(1)</script>" not in html
    assert "&lt;img src=x&gt;" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_missing_json_rejected(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_provider_backed_one_round_report_html(
        [
            "--json",
            str(tmp_path / "missing.json"),
            "--output",
            str(tmp_path / "report.html"),
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert stdout.getvalue() == ""
    assert "provider_one_round_json_read_failed" in stderr.getvalue()


def test_invalid_json_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not-json", encoding="utf-8")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_provider_backed_one_round_report_html(
        ["--json", str(bad), "--output", str(tmp_path / "report.html")],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "provider_one_round_json_invalid_json" in stderr.getvalue()


def test_missing_required_fields_rejected(tmp_path: Path) -> None:
    payload = _safe_payload()
    payload.pop("run_id")

    exit_code, _, _, stderr = _run(tmp_path, payload)

    assert exit_code == 2
    assert "provider_one_round_json_missing_fields" in stderr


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
        "data/coc_runner.db",
    ),
)
def test_unsafe_markers_rejected(tmp_path: Path, marker: str) -> None:
    exit_code, _, _, stderr = _run(tmp_path, _safe_payload(run_id=marker))

    assert exit_code == 2
    assert "provider_one_round_artifact_unsafe" in stderr


def test_renderer_source_has_no_runtime_or_authoritative_imports() -> None:
    source = Path(ai_sandbox_provider_backed_one_round_report_html.__file__).read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    forbidden_import_fragments = (
        "SessionService",
        "repository",
        "review_service",
        "approve",
        "table_loop",
        "api.",
        "fastapi",
        "electron",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
        "local_provider",
    )
    for marker in forbidden_import_fragments:
        assert marker not in import_lines
