from __future__ import annotations

import io
import json
from pathlib import Path

from coc_runner.cli import ai_sandbox_shadow_report_html
from coc_runner.cli.ai_sandbox_shadow_report_html import (
    run_ai_sandbox_shadow_report_html,
)


def _shadow_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "ok": True,
        "mode": "multi_round_shadow_preview",
        "stop_reason": "max_rounds_reached",
        "warnings": [
            "shadow_preview_not_authoritative",
            "canonical_state_not_mutated",
            "synthetic_memory_may_drift",
            "review_required_for_progression",
        ],
        "metadata": {
            "mode": "multi_round_shadow_preview",
            "session_id": "session-fog-hotel-shadow",
            "scenario_title": "雾港旅店的低语",
            "scene_label": "旅店账房",
            "base_state_version": 2,
            "max_rounds": 2,
            "round_count": 2,
            "memory_entry_count": 4,
            "shadow_preview": True,
            "not_authoritative": True,
            "canonical_state_mutated": False,
            "requires_human_review": True,
            "all_rounds_use_same_base_state_version": True,
            "warnings": ["synthetic_memory_may_drift"],
            "memory_entry_ids": ["keeper-r1", "p1-r1", "keeper-r2", "p1-r2"],
            "source_proposal_fingerprints": ["proposal-keeper-r1"],
            "source_visible_summary_fingerprints": ["summary-keeper-r1"],
        },
        "read_model": {
            "session_id": "session-fog-hotel-shadow",
            "scenario_title": "雾港旅店的低语",
            "mode": "multi_round_shadow_preview",
            "state_version": 2,
            "stop_reason": "phase_limit_reached",
            "rounds": [
                {
                    "round_index": 1,
                    "scene_label": "旅店账房",
                    "turn_count": 2,
                },
                {
                    "round_index": 2,
                    "scene_label": "旅店账房",
                    "turn_count": 2,
                },
            ],
        },
        "battle_report_lines": [
            {
                "round_index": 1,
                "speaker": "System",
                "text": "Shadow Round 1 · System：shadow preview drift warning：这些内容基于 synthetic memory，未写入权威状态。",
                "visibility": "system",
                "tags": ["shadow", "synthetic_memory", "drift", "not_authoritative"],
            },
            {
                "round_index": 1,
                "speaker": "Keeper",
                "text": "Shadow Round 1 · Keeper：shadow dry-run，synthetic memory，requires human review，未写入权威状态：旧账册仍是边界焦点。",
                "visibility": "keeper",
                "tags": ["shadow", "dry_run", "synthetic_memory", "not_authoritative"],
            },
            {
                "round_index": 2,
                "speaker": "调查员 ai-investigator-1",
                "text": "Shadow Round 2 · 调查员 ai-investigator-1：shadow dry-run，synthetic memory，requires human review，未写入权威状态：继续观察欠条。",
                "visibility": "public",
                "tags": ["shadow", "dry_run", "synthetic_memory", "not_authoritative"],
            },
        ],
    }
    payload.update(overrides)
    return payload


def _write_json(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _run(
    tmp_path: Path,
    payload: dict[str, object],
    *,
    extra: list[str] | None = None,
) -> tuple[int, Path, str, str]:
    read_model = _write_json(tmp_path / "shadow-read-model.json", payload)
    output_path = tmp_path / "shadow-report.html"
    stdout = io.StringIO()
    stderr = io.StringIO()
    argv = [
        "--read-model",
        str(read_model),
        "--output",
        str(output_path),
        "--title",
        "雾港旅店的低语 · Shadow Preview",
    ]
    if extra:
        argv.extend(extra)
    exit_code = run_ai_sandbox_shadow_report_html(argv, stdout=stdout, stderr=stderr)
    return exit_code, output_path, stdout.getvalue(), stderr.getvalue()


def test_cli_renders_html_from_minimal_shadow_read_model_json(tmp_path: Path) -> None:
    exit_code, output_path, stdout, stderr = _run(tmp_path, _shadow_payload())

    assert exit_code == 0
    assert stderr == ""
    assert "ok" in stdout
    assert output_path.exists()
    assert "<!doctype html>" in output_path.read_text(encoding="utf-8")


def test_html_contains_shadow_synthetic_memory_and_not_authoritative(
    tmp_path: Path,
) -> None:
    _, output_path, _, _ = _run(tmp_path, _shadow_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "shadow preview" in html.lower()
    assert "synthetic memory" in html
    assert "not authoritative" in html.lower()


def test_html_contains_no_db_write_no_auto_approve_and_human_review(
    tmp_path: Path,
) -> None:
    _, output_path, _, _ = _run(tmp_path, _shadow_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "no DB write" in html
    assert "no auto approve" in html
    assert "requires human review" in html


def test_html_renders_multiple_shadow_rounds(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _shadow_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "Shadow Round 1" in html
    assert "Shadow Round 2" in html


def test_html_groups_keeper_and_investigator_lines(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _shadow_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "Keeper" in html
    assert "Investigator" in html
    assert "调查员 ai-investigator-1" in html


def test_html_shows_drift_warning(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _shadow_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "Drift Warning" in html
    assert "synthetic_memory_may_drift" in html


def test_html_shows_stop_reason_max_rounds_reached(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _shadow_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "max_rounds_reached" in html


def test_html_shows_canonical_state_mutated_false(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _shadow_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "canonical_state_mutated=false" in html


def test_markdown_input_is_escaped_text_not_rendered_as_html(tmp_path: Path) -> None:
    preview = tmp_path / "shadow-preview.md"
    preview.write_text(
        "# Shadow\n<b>bold</b>\n[click](javascript:alert(1))",
        encoding="utf-8",
    )

    _, output_path, _, _ = _run(
        tmp_path,
        _shadow_payload(),
        extra=["--preview-markdown", str(preview)],
    )

    html = output_path.read_text(encoding="utf-8")
    assert "<b>bold</b>" not in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html
    assert "[click](javascript:alert(1))" in html


def test_html_escapes_script_in_report_line(tmp_path: Path) -> None:
    payload = _shadow_payload(
        battle_report_lines=[
            {
                "round_index": 1,
                "speaker": "Keeper",
                "text": "Shadow <script>alert(1)</script>",
                "visibility": "keeper",
                "tags": ["shadow"],
            }
        ]
    )

    _, output_path, _, _ = _run(tmp_path, payload)

    html = output_path.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_html_escapes_img_in_title_and_metadata(tmp_path: Path) -> None:
    payload = _shadow_payload(
        metadata={
            **_shadow_payload()["metadata"],
            "scenario_title": '旅店 <img src=x onerror="alert(1)">',
        }
    )

    _, output_path, _, _ = _run(
        tmp_path,
        payload,
        extra=["--title", '<img src=x onerror="alert(2)">'],
    )

    html = output_path.read_text(encoding="utf-8")
    assert '<img src=x onerror="alert(1)">' not in html
    assert '<img src=x onerror="alert(2)">' not in html
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html
    assert "&lt;img src=x onerror=&quot;alert(2)&quot;&gt;" in html


def test_html_source_has_no_raw_context_model_or_provider_markers(
    tmp_path: Path,
) -> None:
    payload = _shadow_payload(
        battle_report_lines=[
            {
                "round_index": 1,
                "speaker": "Keeper",
                "text": "raw_context raw_model_output raw_provider_envelope",
                "visibility": "keeper",
                "tags": ["raw_context"],
            }
        ]
    )

    _, output_path, _, _ = _run(tmp_path, payload)

    html = output_path.read_text(encoding="utf-8")
    assert "raw_context" not in html
    assert "raw_model_output" not in html
    assert "raw_provider_envelope" not in html


def test_html_source_has_no_secret_markers(tmp_path: Path) -> None:
    payload = _shadow_payload(
        battle_report_lines=[
            {
                "round_index": 1,
                "speaker": "Keeper",
                "text": "secret_state_refs private_notes AI_PLAYER_SECRET_MARKER",
                "visibility": "keeper",
                "tags": ["private_notes"],
            }
        ]
    )

    _, output_path, _, _ = _run(tmp_path, payload)

    html = output_path.read_text(encoding="utf-8")
    assert "secret_state_refs" not in html
    assert "private_notes" not in html
    assert "AI_PLAYER_SECRET_MARKER" not in html


def test_html_does_not_imply_production_ai_or_autonomous_campaign(
    tmp_path: Path,
) -> None:
    _, output_path, _, _ = _run(tmp_path, _shadow_payload())

    html = output_path.read_text(encoding="utf-8").lower()
    assert "production ai enabled" not in html
    assert "autonomous campaign" not in html
    assert "live autonomous" not in html
    assert "autopilot" not in html
    assert "auto approve enabled" not in html
    assert "no auto approve" in html


def test_cli_fails_safely_on_invalid_json(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not-json", encoding="utf-8")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_shadow_report_html(
        [
            "--read-model",
            str(bad),
            "--output",
            str(tmp_path / "report.html"),
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert stdout.getvalue() == ""
    assert "shadow_report_read_model_invalid_json" in stderr.getvalue()


def test_cli_fails_safely_on_missing_read_model_json(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_shadow_report_html(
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
    assert "shadow_report_read_model_read_failed" in stderr.getvalue()


def test_cli_has_no_db_or_session_service_dependency() -> None:
    source = Path(ai_sandbox_shadow_report_html.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_cli_has_no_provider_shim_or_model_dependency() -> None:
    source = Path(ai_sandbox_shadow_report_html.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "LocalhostHttpClient" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_shadow_report_html.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
