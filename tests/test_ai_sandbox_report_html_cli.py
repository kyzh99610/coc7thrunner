from __future__ import annotations

import io
import json
from pathlib import Path

from coc_runner.cli import ai_sandbox_report_html
from coc_runner.cli.ai_sandbox_report_html import run_ai_sandbox_report_html


def _read_model(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "session_id": "session-html",
        "scenario_title": "雾港旅店的低语",
        "mode": "read_model_only",
        "state_version": 2,
        "can_continue": False,
        "stop_reason": "manual_review_required",
        "generated_at": "2026-05-08T15:45:11+00:00",
        "safety_flags": [],
        "rounds": [
            {
                "round_index": 1,
                "scene_label": "旅店账房",
                "state_version": 2,
                "turn_count": 2,
                "round_status": "manual_review_required",
                "stop_reason": "manual_review_required",
                "turns": [
                    {
                        "role": "keeper",
                        "actor_id": None,
                        "proposal_fingerprint": "proposal-keeper",
                        "visible_summary_fingerprint": "summary-keeper",
                        "warnings": [],
                    },
                    {
                        "role": "player",
                        "actor_id": "investigator-1",
                        "proposal_fingerprint": "proposal-player",
                        "visible_summary_fingerprint": "summary-player",
                        "warnings": [],
                    },
                ],
            }
        ],
        "battle_report_lines": [
            {
                "round_index": 1,
                "speaker": "Keeper",
                "text": "Round 1 · Keeper：dry-run 拟议，等待人工审核，未写入权威状态：建议核对旧账册和欠条。",
                "visibility": "keeper",
                "tags": ["dry_run", "not_authoritative", "keeper", "dry_run_valid"],
            },
            {
                "round_index": 1,
                "speaker": "调查员 investigator-1",
                "text": "Round 1 · 调查员 investigator-1：dry-run 拟议，等待人工审核，未写入权威状态：调查员观察旅店账房。",
                "visibility": "player",
                "tags": ["dry_run", "not_authoritative", "player", "dry_run_valid"],
            },
        ],
        "artifacts": [
            {
                "role": "keeper",
                "actor_id": None,
                "summary_path": "build-artifacts/keeper-visible-summary.json",
                "dry_run_path": "build-artifacts/keeper-dry-run.json",
            }
        ],
    }
    payload.update(overrides)
    return payload


def _write_json(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _run(tmp_path: Path, payload: dict[str, object], *, extra: list[str] | None = None):
    read_model = _write_json(tmp_path / "read-model.json", payload)
    output_path = tmp_path / "report.html"
    stdout = io.StringIO()
    stderr = io.StringIO()
    argv = [
        "--read-model",
        str(read_model),
        "--output",
        str(output_path),
        "--title",
        "雾港旅店的低语 · AI Sandbox Preview",
    ]
    if extra:
        argv.extend(extra)
    exit_code = run_ai_sandbox_report_html(argv, stdout=stdout, stderr=stderr)
    return exit_code, output_path, stdout.getvalue(), stderr.getvalue()


def test_cli_renders_html_from_minimal_read_model_json(tmp_path: Path) -> None:
    exit_code, output_path, stdout, stderr = _run(tmp_path, _read_model())

    assert exit_code == 0
    assert stderr == ""
    assert "ok" in stdout
    assert output_path.exists()
    assert "<!doctype html>" in output_path.read_text(encoding="utf-8")


def test_html_contains_scenario_scene_state_and_stop_reason(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _read_model())

    html = output_path.read_text(encoding="utf-8")

    assert "雾港旅店的低语" in html
    assert "旅店账房" in html
    assert "State version" in html
    assert "manual_review_required" in html


def test_html_contains_dry_run_review_and_not_authoritative_wording(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _read_model())

    html = output_path.read_text(encoding="utf-8")

    assert "dry-run 拟议" in html
    assert "等待人工审核" in html
    assert "未写入权威状态" in html
    assert "已批准" not in html


def test_html_renders_battle_report_lines(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _read_model())

    html = output_path.read_text(encoding="utf-8")

    assert "Battle Report" in html
    assert "Keeper" in html
    assert "调查员 investigator-1" in html
    assert "旧账册和欠条" in html


def test_html_escapes_script_in_battle_report_text(tmp_path: Path) -> None:
    payload = _read_model(
        battle_report_lines=[
            {
                "round_index": 1,
                "speaker": "Keeper",
                "text": "Round 1 <script>alert(1)</script>",
                "visibility": "keeper",
                "tags": ["dry_run"],
            }
        ]
    )

    _, output_path, _, _ = _run(tmp_path, payload)

    html = output_path.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_html_escapes_img_in_scenario_and_title_fields(tmp_path: Path) -> None:
    payload = _read_model(scenario_title='旅店 <img src=x onerror="alert(1)">')

    _, output_path, _, _ = _run(tmp_path, payload, extra=["--title", '<img src=x onerror="alert(2)">'])

    html = output_path.read_text(encoding="utf-8")
    assert '<img src=x onerror="alert(1)">' not in html
    assert '<img src=x onerror="alert(2)">' not in html
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html
    assert "&lt;img src=x onerror=&quot;alert(2)&quot;&gt;" in html


def test_html_does_not_render_raw_markdown_as_html(tmp_path: Path) -> None:
    preview = tmp_path / "preview.md"
    preview.write_text("# Title\n<b>bold</b>\n[click](javascript:alert(1))", encoding="utf-8")

    _, output_path, _, _ = _run(
        tmp_path,
        _read_model(),
        extra=["--preview-markdown", str(preview)],
    )

    html = output_path.read_text(encoding="utf-8")
    assert "<b>bold</b>" not in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html
    assert "[click](javascript:alert(1))" in html


def test_html_shows_safety_flags_if_present(tmp_path: Path) -> None:
    payload = _read_model(
        stop_reason="safety_stop",
        safety_flags=["direct_execution_marker", "forbidden_marker"],
    )

    _, output_path, _, _ = _run(tmp_path, payload)

    html = output_path.read_text(encoding="utf-8")
    assert "Safety Flags" in html
    assert "direct_execution_marker" in html
    assert "forbidden_marker" in html


def test_html_collapses_technical_metadata_by_default(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _read_model())

    html = output_path.read_text(encoding="utf-8")

    assert "<details" in html
    assert "Technical metadata (sanitized)" in html
    assert "proposal-keeper" in html


def test_cli_fails_safely_on_missing_read_model_file(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_report_html(
        [
            "--read-model",
            str(tmp_path / "missing.json"),
            "--output",
            str(tmp_path / "report.html"),
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert stdout.getvalue() == ""
    assert "sandbox_report_read_model_read_failed" in stderr.getvalue()


def test_cli_fails_safely_on_invalid_json(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not-json", encoding="utf-8")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_report_html(
        ["--read-model", str(bad), "--output", str(tmp_path / "report.html")],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "sandbox_report_read_model_invalid_json" in stderr.getvalue()


def test_cli_has_no_db_or_session_service_dependency() -> None:
    source = Path(ai_sandbox_report_html.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_cli_has_no_provider_shim_or_model_dependency() -> None:
    source = Path(ai_sandbox_report_html.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "LocalhostHttpClient" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_has_no_api_route_or_table_loop_dependency() -> None:
    source = Path(ai_sandbox_report_html.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()

