from __future__ import annotations

import io
import json
from pathlib import Path

from coc_runner.cli import ai_sandbox_selection_report_html
from coc_runner.cli.ai_sandbox_selection_report_html import (
    run_ai_sandbox_selection_report_html,
)


HIDDEN_SENTINEL = "KP_ONLY_HIDDEN_LEDGER_TRUTH"
PRIVATE_TEXT = "PRIVATE_BACKGROUND_SHOULD_NOT_RENDER"


def _selection_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "ok": True,
        "mode": "artifact_only_selection_preview",
        "boundaries": {
            "artifact_only": True,
            "not_canonical_actors": True,
            "no_db_write": True,
            "no_auto_approve": True,
            "no_model_call": True,
        },
        "validation": {
            "scenario": {"is_valid": True, "errors": []},
            "party": {"is_valid": True, "errors": []},
            "model_profile": {"is_valid": True, "errors": []},
        },
        "scenario": {
            "player_preview": {
                "scenario_id": "scenario-fog-hotel",
                "title": "雾港旅店的低语",
                "tone": "潮湿、压抑",
                "era": "1920s",
                "location": "雾港",
                "public_premise": "调查员来到雾港旅店调查旧账册异常。",
                "initial_visible_facts": ["旅店账房", "旧账册", "欠条", "秦老板"],
                "available_investigator_hooks": ["旧账册异常"],
            },
            "keeper_preview": {
                "scenario_id": "scenario-fog-hotel",
                "title": "雾港旅店的低语",
                "kp_only_premise": "账房隐藏了旧海图和欠条的秘密线索。",
                "initial_hidden_facts": [HIDDEN_SENTINEL],
            },
            "log_metadata": {
                "scenario_id": "scenario-fog-hotel",
                "title": "雾港旅店的低语",
                "fingerprint": "scenario-fingerprint",
            },
        },
        "party": {
            "public_preview": {
                "party_id": "party-fog-hotel-preview",
                "scenario_id": "scenario-fog-hotel",
                "count": 2,
                "random_seed": "42",
                "fingerprint": "party-fingerprint",
                "party_public_hook": "队伍被旧账册异常牵连。",
                "coverage_hints": ["social", "investigation"],
                "model_profile": {
                    "profile_id": "local-qwen36-preview",
                    "display_name": "Local Qwen preview profile",
                    "fingerprint": "model-fingerprint",
                    "localhost_only": True,
                },
            },
            "log_metadata": {
                "party_id": "party-fog-hotel-preview",
                "scenario_id": "scenario-fog-hotel",
                "count": 2,
                "random_seed": "42",
                "actor_ids": ["ai-investigator-1", "ai-investigator-2"],
                "fingerprint": "party-fingerprint",
            },
            "runner_actor_plans": [
                {
                    "actor_id": "ai-investigator-1",
                    "display_name": "沈砚",
                    "role": "player",
                    "order": 2,
                    "model_profile": "local-qwen36-preview",
                },
                {
                    "actor_id": "ai-investigator-2",
                    "display_name": "许棠",
                    "role": "player",
                    "order": 3,
                    "model_profile": "local-qwen36-preview",
                },
            ],
        },
        "investigators": [
            {
                "actor_id": "ai-investigator-1",
                "public_preview": {
                    "actor_id": "ai-investigator-1",
                    "display_name": "沈砚",
                    "occupation": "退役水手",
                    "archetype": "physical",
                    "public_background": "熟悉雾港码头。",
                    "motivation": "确认货物去向。",
                    "investigation_style": "观察环境与退路",
                    "speaking_style": "直接、少言",
                    "skill_focus": ["聆听", "格斗"],
                    "relationship_hooks": ["雾港码头旧识。"],
                    "model_profile": "local-qwen36-preview",
                    "private_background": PRIVATE_TEXT,
                },
                "private_preview_metadata": {
                    "actor_id": "ai-investigator-1",
                    "fingerprint": "private-fingerprint",
                    "relationship_hook_count": 1,
                },
            }
        ],
        "fingerprints": {
            "scenario": "scenario-fingerprint",
            "party": "party-fingerprint",
            "model_profile": "model-fingerprint",
        },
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
):
    selection_json = _write_json(tmp_path / "selection-preview.json", payload)
    output_path = tmp_path / "selection-report.html"
    stdout = io.StringIO()
    stderr = io.StringIO()
    argv = [
        "--selection-json",
        str(selection_json),
        "--output",
        str(output_path),
        "--title",
        "雾港旅店的低语 · AI Sandbox Selection Preview",
    ]
    if extra:
        argv.extend(extra)
    exit_code = run_ai_sandbox_selection_report_html(
        argv,
        stdout=stdout,
        stderr=stderr,
    )
    return exit_code, output_path, stdout.getvalue(), stderr.getvalue()


def test_cli_renders_html_from_minimal_selection_preview_json(tmp_path: Path) -> None:
    exit_code, output_path, stdout, stderr = _run(tmp_path, _selection_payload())

    assert exit_code == 0
    assert stderr == ""
    assert "artifact_only_selection_preview" in stdout
    assert "<!doctype html>" in output_path.read_text(encoding="utf-8")


def test_html_contains_boundary_wording(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _selection_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "Artifact-only preview" in html
    assert "Not canonical actors" in html
    assert "No DB write" in html
    assert "No auto approve" in html


def test_html_renders_scenario_public_premise(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _selection_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "Scenario Public Preview" in html
    assert "调查员来到雾港旅店调查旧账册异常" in html


def test_html_renders_party_and_investigator_cards(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _selection_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "Party Preview" in html
    assert "Investigators" in html
    assert "沈砚" in html
    assert "熟悉雾港码头" in html


def test_html_renders_runner_actor_plans_in_collapsed_section(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _selection_payload())

    html = output_path.read_text(encoding="utf-8")
    assert "<summary>Runner Actor Plans</summary>" in html
    assert "ai-investigator-1" in html
    assert "role=player" in html


def test_html_escapes_script_in_scenario_title_or_premise(tmp_path: Path) -> None:
    payload = _selection_payload()
    payload["scenario"]["player_preview"]["title"] = "<script>title()</script>"
    payload["scenario"]["player_preview"]["public_premise"] = "<script>alert(1)</script>"

    _, output_path, _, _ = _run(tmp_path, payload)

    html = output_path.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_html_escapes_img_in_investigator_display_name(tmp_path: Path) -> None:
    payload = _selection_payload()
    payload["investigators"][0]["public_preview"]["display_name"] = (
        '<img src=x onerror="alert(1)">'
    )

    _, output_path, _, _ = _run(tmp_path, payload)

    html = output_path.read_text(encoding="utf-8")
    assert '<img src=x onerror="alert(1)">' not in html
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html


def test_markdown_input_is_escaped_text_not_rendered_as_html(tmp_path: Path) -> None:
    markdown = tmp_path / "selection.md"
    markdown.write_text("# Title\n<b>bold</b>\n[click](javascript:alert(1))", encoding="utf-8")

    _, output_path, _, _ = _run(
        tmp_path,
        _selection_payload(),
        extra=["--selection-markdown", str(markdown)],
    )

    html = output_path.read_text(encoding="utf-8")
    assert "<b>bold</b>" not in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html
    assert "[click](javascript:alert(1))" in html


def test_public_html_section_excludes_hidden_sentinel(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _selection_payload())

    html = output_path.read_text(encoding="utf-8")
    public_section = html.split('<details class="panel keeper-only"', maxsplit=1)[0]
    assert HIDDEN_SENTINEL not in public_section


def test_public_investigator_card_excludes_private_background(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _selection_payload())

    html = output_path.read_text(encoding="utf-8")
    public_section = html.split('<details class="panel keeper-only"', maxsplit=1)[0]
    assert PRIVATE_TEXT not in public_section
    assert "private_background" not in public_section


def test_keeper_only_section_is_labeled_and_collapsed(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, _selection_payload())

    html = output_path.read_text(encoding="utf-8")
    assert '<details class="panel keeper-only">' in html
    assert "Keeper-only Preview (collapsed)" in html
    assert HIDDEN_SENTINEL in html


def test_cli_fails_safely_on_invalid_json(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not-json", encoding="utf-8")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_selection_report_html(
        ["--selection-json", str(bad), "--output", str(tmp_path / "out.html")],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "sandbox_selection_report_json_invalid" in stderr.getvalue()


def test_cli_fails_safely_on_missing_selection_json(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_selection_report_html(
        [
            "--selection-json",
            str(tmp_path / "missing.json"),
            "--output",
            str(tmp_path / "out.html"),
        ],
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert stdout.getvalue() == ""
    assert "sandbox_selection_report_json_read_failed" in stderr.getvalue()


def test_cli_has_no_db_or_session_service_dependency() -> None:
    source = Path(ai_sandbox_selection_report_html.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_cli_has_no_provider_shim_or_runtime_model_dependency() -> None:
    source = Path(ai_sandbox_selection_report_html.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_selection_report_html.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
