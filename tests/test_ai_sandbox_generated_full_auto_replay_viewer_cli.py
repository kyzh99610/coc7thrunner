from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pytest

from coc_runner.cli.ai_sandbox_generated_full_auto_replay_viewer import (
    run_ai_sandbox_generated_full_auto_replay_viewer,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)
from coc_runner.application.ai_sandbox_cyber_cricket_telemetry_diagnostics import (
    build_cyber_cricket_telemetry_diagnostic_run,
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

VIEWER_FLAGS = (
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)


def test_renderer_creates_html_and_markdown(tmp_path: Path) -> None:
    result = _render_viewer(tmp_path)

    assert result.code == 0
    assert result.html_path.exists()
    assert result.markdown_path.exists()
    assert result.html.startswith("<!doctype html>")


@pytest.mark.parametrize(
    "required_text",
    (
        "Generated Full-Auto Replay Viewer",
        "Cyber-cricket observer view",
        "AI KP + AI PL roster",
        "Round-by-round timeline",
        "Operator replay highlights",
        "回放高亮",
        "交接注意点",
        "operator_highlights_present",
        "handoff_notes_present",
        "operator_attention_item_count",
        "Battle-log summary",
        "逐轮战报",
        "本轮发生了什么",
        "关键行动",
        "KP 回应",
        "线索 / 压力变化",
        "下一轮钩子",
        "可读回放摘要",
        "battle_log_summary_present",
        "round_next_hook_present",
        "Observer summary",
        "CoC rule cue summary",
        "Cyber-cricket telemetry",
        "塞博斗蛐蛐可看性指标",
        "viewer_readiness_score",
        "run_quality_label",
        "Action semantics",
        "行动语义",
        "AI PL action intents",
        "AI KP response types",
        "Scene progression tags",
        "Action choice reason",
        "行动选择原因",
        "Action coherence",
        "行动连贯性",
        "player_action_diversity_count",
        "scene_progression_count",
        "action_repetition_count",
        "action_diversity_score",
        "action_coherence_score",
        "action coherence score",
        "variant_action_profile_match",
        "previous_turn_link_present",
        "has_action_semantics",
        "viewer_readiness_explanation",
        "quality_label_reason",
        "recommended_operator_attention",
        "可看性说明",
        "质量标签原因",
        "建议关注点",
        "Clue progression",
        "Stop reason",
        "Run fingerprint",
        "Sandbox only",
        "Artifact-only",
        "Not authoritative",
        "No DB write",
        "No real provider",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
        "Requires human review for handoff",
        "Investigation continuity ledger",
        "调查连续性账本",
        "NPC 说法",
        "线索线",
        "未解问题",
        "可能矛盾",
        "下一调查优先级",
        "ledger_context_included",
        "ledger_public_safe",
    ),
)
def test_html_contains_required_text(tmp_path: Path, required_text: str) -> None:
    assert required_text in _render_viewer(tmp_path).html


@pytest.mark.parametrize(
    "required_text",
    (
        "Round-by-round timeline",
        "Operator replay highlights",
        "回放高亮",
        "交接注意点",
        "operator_highlights_present",
        "handoff_notes_present",
        "operator_attention_item_count",
        "Battle-log summary",
        "逐轮战报",
        "下一轮钩子",
        "可读回放摘要",
        "battle_log_summary_present",
        "round_next_hook_present",
        "CoC rule cue summary",
        "Cyber-cricket telemetry",
        "Action semantics",
        "行动语义",
        "AI PL action intents",
        "AI KP response types",
        "Scene progression tags",
        "Action choice reason",
        "行动选择原因",
        "Action coherence",
        "行动连贯性",
        "action_repetition_count",
        "action_diversity_score",
        "action_coherence_score",
        "variant_action_profile_match",
        "previous_turn_link_present",
        "viewer_readiness_explanation",
        "quality_label_reason",
        "Clue progression",
        "Investigation continuity ledger",
        "调查连续性账本",
        "NPC 说法",
        "线索线",
        "未解问题",
        "可能矛盾",
        "下一调查优先级",
        "ledger_context_included",
        "ledger_public_safe",
    ),
)
def test_markdown_contains_observer_sections(
    tmp_path: Path,
    required_text: str,
) -> None:
    assert required_text in _render_viewer(tmp_path).markdown


def test_html_escapes_dynamic_text(tmp_path: Path) -> None:
    artifacts = _generate_preview(tmp_path)
    payload = json.loads(artifacts.json_path.read_text(encoding="utf-8"))
    payload["party_roster"][0]["display_name"] = "<script>alert(1)</script>"
    artifacts.json_path.write_text(json.dumps(payload), encoding="utf-8")
    result = _render_viewer(tmp_path, artifacts=artifacts)

    assert result.code == 0
    assert "<script>alert(1)</script>" not in result.html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in result.html


def test_replay_viewer_contains_npc_claim_memory_section(tmp_path: Path) -> None:
    result = _render_viewer(tmp_path)

    assert "NPC claim memory" in result.combined_text
    assert "NPC 说法记忆" in result.combined_text
    assert "Named NPCs" in result.combined_text
    assert "具名 NPC" in result.combined_text
    assert "NPC claims" in result.combined_text
    assert "NPC 说法" in result.combined_text
    assert "Possible NPC contradictions" in result.combined_text
    assert "NPC 可能矛盾" in result.combined_text
    assert "NPC follow-up" in result.combined_text
    assert "NPC 追问" in result.combined_text


def test_replay_viewer_contains_clue_graph_section(tmp_path: Path) -> None:
    result = _render_viewer(tmp_path)

    assert "Clue graph consistency" in result.combined_text
    assert "线索图一致性" in result.combined_text
    assert "Clue nodes" in result.combined_text
    assert "线索节点" in result.combined_text
    assert "Clue dependencies" in result.combined_text
    assert "线索依赖" in result.combined_text
    assert "Supports / challenges NPC claims" in result.combined_text
    assert "支持 / 挑战 NPC 说法" in result.combined_text
    assert "Unresolved clue links" in result.combined_text
    assert "未解线索关联" in result.combined_text


def test_replay_viewer_contains_real_provider_success_section(tmp_path: Path) -> None:
    result = _render_viewer(
        tmp_path,
        artifacts=_real_provider_success_artifacts(tmp_path),
    )

    assert "Real provider success" in result.combined_text
    assert "真实 provider 已跑通" in result.combined_text
    assert "Localhost Ollama" in result.combined_text
    assert "qwen2.5:1.5b" in result.combined_text
    assert "max_rounds_reached" in result.combined_text
    assert "raw_provider_body_persisted=false" in result.combined_text
    assert "Battle-log summary" in result.combined_text
    assert "Operator replay highlights" in result.combined_text


def test_html_has_no_external_js_or_remote_images(tmp_path: Path) -> None:
    html = _render_viewer(tmp_path).html.casefold()

    assert "<script" not in html
    assert 'src="http' not in html
    assert "<img" not in html


def test_replay_viewer_renders_needs_more_clues_diagnostic(tmp_path: Path) -> None:
    result = _render_viewer(
        tmp_path,
        artifacts=_diagnostic_artifacts(tmp_path, "needs-more-clues"),
    )

    assert result.code == 0
    assert "needs-more-clues" in result.combined_text
    assert "需要更多线索" in result.combined_text
    assert "viewer_readiness_score" in result.combined_text
    assert "viewer_readiness_explanation" in result.combined_text
    assert "quality_label_reason" in result.combined_text
    assert "weak or missing" in result.combined_text
    assert "建议关注点" in result.combined_text


def test_replay_viewer_renders_stopped_for_adjudication_diagnostic(tmp_path: Path) -> None:
    result = _render_viewer(
        tmp_path,
        artifacts=_diagnostic_artifacts(tmp_path, "stopped-for-adjudication"),
    )

    assert result.code == 0
    assert "stopped-for-adjudication" in result.combined_text
    assert "需要 Keeper 裁定" in result.combined_text
    assert "viewer_readiness_score" in result.combined_text
    assert "Keeper adjudication" in result.combined_text
    assert "质量标签原因" in result.combined_text


def test_public_viewer_does_not_expose_raw_private_truth(tmp_path: Path) -> None:
    text = _render_viewer(tmp_path).combined_text

    assert "KP-only truth raw" not in text
    assert "player-private raw" not in text
    assert "raw_kp_truth" not in text
    assert "private_background_fingerprint" not in text


@pytest.mark.parametrize("flag", VIEWER_FLAGS)
def test_rejects_missing_required_ack(tmp_path: Path, flag: str) -> None:
    result = _render_viewer(tmp_path, omit=(flag,))

    assert result.code == 2
    assert flag in result.stderr


def test_rejects_output_traversal(tmp_path: Path) -> None:
    result = _render_viewer(tmp_path, output_html=Path("..") / "unsafe.html")

    assert result.code == 2
    assert "traversal" in result.stderr


def test_rejects_data_coc_runner_db_output(tmp_path: Path) -> None:
    result = _render_viewer(
        tmp_path,
        output_html=tmp_path / "data" / "coc_runner.db",
    )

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
    artifacts = _generate_preview(tmp_path)
    payload = json.loads(artifacts.json_path.read_text(encoding="utf-8"))
    payload["warnings"] = [marker]
    artifacts.json_path.write_text(json.dumps(payload), encoding="utf-8")
    result = _render_viewer(tmp_path, artifacts=artifacts)

    assert result.code == 2
    assert marker in result.stderr


def test_source_has_no_process_manager_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_generated_full_auto_replay_viewer.py"
    ).read_text(encoding="utf-8")
    assert "subprocess" not in source
    assert "Popen" not in source
    assert ".run(" not in source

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


class ViewerResult:
    def __init__(
        self,
        *,
        code: int,
        stdout: str,
        stderr: str,
        html_path: Path,
        markdown_path: Path,
    ) -> None:
        self.code = code
        self.stdout = stdout
        self.stderr = stderr
        self.html_path = html_path
        self.markdown_path = markdown_path
        self.html = html_path.read_text(encoding="utf-8") if html_path.exists() else ""
        self.markdown = (
            markdown_path.read_text(encoding="utf-8") if markdown_path.exists() else ""
        )
        self.combined_text = f"{self.html}\n{self.markdown}"


def _generate_preview(tmp_path: Path) -> PreviewArtifacts:
    output_dir = tmp_path / "phase27g-source"
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_provider_full_auto_preview(
        [
            "--sample",
            "generated-fog-hotel-full-auto",
            "--players",
            "3",
            "--max-rounds",
            "2",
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


def _diagnostic_artifacts(tmp_path: Path, diagnostic_id: str) -> PreviewArtifacts:
    output_dir = tmp_path / f"diagnostic-{diagnostic_id}"
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "generated-provider-full-auto-run.json"
    preview_path = output_dir / "generated-provider-full-auto-preview.md"
    summary_path = output_dir / "generated-provider-full-auto-run-summary.md"
    payload = build_cyber_cricket_telemetry_diagnostic_run(diagnostic_id)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    preview_path.write_text(
        "\n".join(
            (
                "# Diagnostic preview",
                "Cyber-cricket telemetry",
                f"run_quality_label={payload['cyber_cricket_telemetry']['run_quality_label']}",
                f"viewer_readiness_score={payload['cyber_cricket_telemetry']['viewer_readiness_score']}",
            )
        ),
        encoding="utf-8",
    )
    summary_path.write_text("# Diagnostic summary\n", encoding="utf-8")
    return PreviewArtifacts(
        json_path=json_path,
        preview_path=preview_path,
        summary_path=summary_path,
    )


def _real_provider_success_artifacts(tmp_path: Path) -> PreviewArtifacts:
    source = _generate_preview(tmp_path)
    output_dir = tmp_path / "real-provider-success-replay-source"
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "generated-provider-full-auto-run.json"
    preview_path = output_dir / "generated-provider-full-auto-preview.md"
    summary_path = output_dir / "generated-provider-full-auto-run-summary.md"
    payload = json.loads(source.json_path.read_text(encoding="utf-8"))
    payload.update(
        {
            "provider_mode": "real_provider_flag",
            "mock_provider": False,
            "real_provider_mode": True,
            "actual_http_transport": True,
            "test_http_server": False,
            "real_network_call": True,
            "fake_server_evidence_not_real_success": False,
            "not_mock_provider": True,
            "not_fake_server": True,
            "provider_called": True,
            "real_provider_success": True,
            "real_provider_smoke_status": "completed",
            "provider_preset": "ollama-generate",
            "provider_request_shape": "ollama-generate.prompt",
            "provider_response_shape": "ollama-generate.response",
            "provider_model": "qwen2.5:1.5b",
            "provider_model_source": "ollama_tags",
            "provider_base_url_host": "127.0.0.1",
            "stop_reason": "max_rounds_reached",
            "scenario_generated": True,
            "party_generated": True,
            "loop_ran": True,
            "run_completed": True,
            "max_rounds_reached": True,
            "real_provider_touched": True,
            "raw_provider_body_persisted": False,
        }
    )
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    preview_path.write_text(
        "\n".join(
            (
                "# Preview",
                "Real provider success",
                "真实 provider 已跑通",
                "provider_model=qwen2.5:1.5b",
                "stop_reason=max_rounds_reached",
                "raw_provider_body_persisted=false",
            )
        ),
        encoding="utf-8",
    )
    summary_path.write_text(
        "# Summary\n- real provider success: `true`\n",
        encoding="utf-8",
    )
    return PreviewArtifacts(
        json_path=json_path,
        preview_path=preview_path,
        summary_path=summary_path,
    )


def _render_viewer(
    tmp_path: Path,
    *,
    artifacts: PreviewArtifacts | None = None,
    omit: tuple[str, ...] = (),
    output_html: Path | None = None,
) -> ViewerResult:
    source = artifacts or _generate_preview(tmp_path)
    html_path = output_html or tmp_path / "phase27g" / "generated-full-auto-replay-viewer.html"
    markdown_path = tmp_path / "phase27g" / "generated-full-auto-replay-viewer.md"
    args = [
        "--run-json",
        str(source.json_path),
        "--preview-md",
        str(source.preview_path),
        "--summary-md",
        str(source.summary_path),
        "--output-html",
        str(html_path),
        "--output-md",
        str(markdown_path),
        *VIEWER_FLAGS,
    ]
    filtered_args = [arg for arg in args if arg not in set(omit)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_full_auto_replay_viewer(
        filtered_args,
        stdout=stdout,
        stderr=stderr,
    )
    return ViewerResult(
        code=code,
        stdout=stdout.getvalue(),
        stderr=stderr.getvalue(),
        html_path=html_path,
        markdown_path=markdown_path,
    )
