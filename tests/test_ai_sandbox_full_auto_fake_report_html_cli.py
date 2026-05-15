from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli import ai_sandbox_full_auto_fake_report_html
from coc_runner.cli.ai_sandbox_full_auto_fake_report_html import (
    run_ai_sandbox_full_auto_fake_report_html,
)


def _safe_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "ok": True,
        "run_id": "full-auto-fake-run-001",
        "scenario_id": "scenario-fog-hotel-full-auto",
        "party_id": "party-fog-hotel-full-auto",
        "sample": "fog-hotel-full-auto",
        "players": 3,
        "rounds_requested": 2,
        "rounds_completed": 2,
        "stop_reason": "max_rounds_reached",
        "actor_order": [
            "keeper",
            "investigator-1",
            "investigator-2",
            "investigator-3",
        ],
        "timeline_event_count": 8,
        "memory_entry_count": 8,
        "consequence_count": 8,
        "final_state_fingerprint": "fp-final-state",
        "observer_report_id": "observer-report-full-auto-fake-run-001",
        "observer_report_fingerprint": "fp-observer-report",
        "run_history_snapshot_id": "run-history-full-auto-fake-run-001",
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "requires_human_review_for_handoff": True,
        "fake_model": True,
        "full_auto_sandbox": True,
        "synthetic_sandbox_state": True,
        "provider_called": False,
        "model_called": False,
        "db_written": False,
        "auto_approved": False,
        "table_loop_used": False,
        "no_db_write": True,
        "no_provider": True,
        "no_model_call": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "actor_outputs": [],
        "warnings": [],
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
    markdown_text: str | None = "Full-auto fake sandbox preview\nAI KP + 3 AI PL",
) -> tuple[int, Path, str, str]:
    json_path = _write_json(tmp_path / "full-auto-fake-run.json", payload or _safe_payload())
    markdown_path = tmp_path / "full-auto-fake-preview.md"
    if markdown_text is not None:
        markdown_path.write_text(markdown_text, encoding="utf-8")
    output_path = tmp_path / "full-auto-fake-report.html"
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
    exit_code = run_ai_sandbox_full_auto_fake_report_html(
        argv,
        stdout=stdout,
        stderr=stderr,
    )
    return exit_code, output_path, stdout.getvalue(), stderr.getvalue()


def _html(output_path: Path) -> str:
    return output_path.read_text(encoding="utf-8")


def test_renders_html_from_safe_json_and_markdown(tmp_path: Path) -> None:
    exit_code, output_path, stdout, stderr = _run(tmp_path)

    assert exit_code == 0
    assert stderr == ""
    assert json.loads(stdout)["ok"] is True
    assert output_path.exists()
    assert "<!doctype html>" in _html(output_path)


@pytest.mark.parametrize(
    "required_text",
    (
        "AI Sandbox Full-Auto Fake Run",
        "fake-model",
        "full-auto sandbox",
        "synthetic sandbox state",
        "AI KP",
        "AI PL",
        "actor order",
        "stop reason",
        "canonical_state_mutated=false",
        "requires human review",
        "no DB write",
        "no provider call",
        "no model call",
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


def test_missing_json_rejected(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_full_auto_fake_report_html(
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
    assert "full_auto_fake_json_read_failed" in stderr.getvalue()


def test_invalid_json_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not-json", encoding="utf-8")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_full_auto_fake_report_html(
        ["--json", str(bad), "--output", str(tmp_path / "report.html")],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "full_auto_fake_json_invalid_json" in stderr.getvalue()


def test_missing_required_fields_rejected(tmp_path: Path) -> None:
    payload = _safe_payload()
    payload.pop("run_id")

    exit_code, _, _, stderr = _run(tmp_path, payload)

    assert exit_code == 2
    assert "full_auto_fake_json_missing_fields" in stderr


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
    assert "full_auto_fake_artifact_unsafe" in stderr


def test_renderer_source_has_no_runtime_or_authoritative_imports() -> None:
    source = Path(ai_sandbox_full_auto_fake_report_html.__file__).read_text(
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

