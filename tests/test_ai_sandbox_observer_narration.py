from __future__ import annotations

import io
import json
from pathlib import Path

from coc_runner.application.ai_sandbox_observer_narration import (
    SPECTATOR_PROSE_RICH,
    SPECTATOR_PROSE_READABLE,
    SPECTATOR_READABLE,
    SPECTATOR_TOO_TEMPLATE,
    SPECTATOR_TOO_MECHANICAL,
    build_observer_narration,
    detect_template_phrases,
    spectator_prose_quality_label,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_replay_viewer import (
    run_ai_sandbox_generated_full_auto_replay_viewer,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_report_html import (
    run_ai_sandbox_generated_provider_full_auto_report_html,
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


def test_observer_narration_builds_spectator_readable_summary() -> None:
    narration = build_observer_narration(_public_safe_run_payload())

    assert narration["spectator_readability_label"] == SPECTATOR_READABLE
    assert narration["observer_narration_summary"]
    assert narration["observer_narration_summary_zh"]
    assert narration["round_observer_beats"]
    assert narration["highlighted_investigator_actions"]
    assert narration["highlighted_npc_claim_moments"]
    assert narration["highlighted_clue_graph_moments"]
    assert narration["next_scene_hook"]


def test_observer_narration_empty_payload_is_marked_mechanical() -> None:
    narration = build_observer_narration({})

    assert narration["spectator_readability_label"] == SPECTATOR_TOO_MECHANICAL


def test_observer_narration_excludes_raw_provider_and_private_markers() -> None:
    payload = _public_safe_run_payload()
    payload["raw_provider_body"] = "secret model bytes"
    payload["raw_model_output"] = "secret model text"
    payload["round_battle_logs"][0]["round_battle_log_summary_zh"] = (
        "raw_provider_body should not survive"
    )

    rendered = json.dumps(
        build_observer_narration(payload),
        ensure_ascii=False,
        sort_keys=True,
    )

    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "secret model" not in rendered
    assert "private_notes" not in rendered


def test_observer_narration_polishes_placeholder_phrases() -> None:
    payload = _public_safe_run_payload()
    payload["round_battle_logs"][0]["round_battle_log_summary_zh"] = (
        "第 1 轮：行动原因：简短公开原因。线索推进，线索推进。"
    )
    payload["timeline"][0]["turn_readable_summary_zh"] = (
        "investigator-1 选择追问证词，行动原因：简短公开原因；"
        "场景推进到线索推进。"
    )

    narration = build_observer_narration(payload)
    rendered = json.dumps(narration, ensure_ascii=False, sort_keys=True)

    assert "简短公开原因" not in rendered
    assert "线索推进，线索推进" not in rendered
    assert "investigator-1" in rendered
    assert "追问证词" in rendered
    assert "保安日志" in rendered
    assert "馆长林女士" in rendered
    assert "下一幕" in rendered
    assert "hidden solution" not in rendered
    assert narration["spectator_prose_quality_label"] in {
        SPECTATOR_PROSE_RICH,
        SPECTATOR_PROSE_READABLE,
    }


def test_observer_narration_normalizes_sentence_join_punctuation() -> None:
    payload = _public_safe_run_payload()
    payload["round_battle_logs"][0]["round_battle_log_summary_zh"] = (
        "第 1 轮：KP 回应：frame_scene。行动原因：简短公开原因。。"
    )
    payload["timeline"][0]["turn_readable_summary_zh"] = (
        "investigator-1 选择追问证词，行动原因：简短公开原因；"
        "场景推进到线索推进。"
    )

    rendered = json.dumps(
        build_observer_narration(payload),
        ensure_ascii=False,
        sort_keys=True,
    )

    assert "，；" not in rendered
    assert "。。" not in rendered
    assert "比对investigator" not in rendered
    assert "。KP" not in rendered


def test_observer_narration_prefers_chinese_npc_and_clue_labels() -> None:
    payload = _public_safe_run_payload()
    payload["npc_claim_memory"]["npc_claim_threads"][0]["npc_display_name"] = "夜班柜员"
    payload["npc_claim_memory"]["npc_claim_threads"][0]["claim_summary_zh"] = (
        "行动原因：简短公开原因。"
    )
    payload["clue_graph_consistency"]["clue_nodes"] = [
        {
            "source_round": 1,
            "clue_id": "wet-footprint",
            "clue_label": "Wet footprint",
            "clue_label_zh": "潮湿脚印",
        }
    ]
    payload["clue_graph_consistency"]["clue_edges"][0]["from_clue_id"] = "wet-footprint"
    payload["clue_graph_consistency"]["clue_edges"][0]["relation_summary_zh"] = (
        "公开线索关系挑战 NPC 说法。"
    )

    narration = build_observer_narration(payload)
    rendered = json.dumps(narration, ensure_ascii=False, sort_keys=True)

    assert "夜班柜员 的说法" not in rendered
    assert "夜班柜员的" in rendered
    assert "潮湿脚印" in rendered
    assert "wet-footprint" in rendered
    assert "wet-footprint 的" not in rendered


def test_observer_narration_does_not_duplicate_next_scene_hooks() -> None:
    payload = _public_safe_run_payload()
    payload["round_battle_logs"][0]["round_next_hook_zh"] = (
        "下一轮继续核对夜班柜员的说法。"
    )
    payload["round_battle_logs"][1]["round_next_hook_zh"] = (
        "下一轮继续核对夜班柜员的说法。"
    )

    narration = build_observer_narration(payload)
    prose = narration["observer_prose_summary_zh"]

    assert "下一幕" not in prose
    assert prose.count("下一轮") == 1


def test_template_phrase_detection_and_quality_label() -> None:
    template_text = "简短公开原因。线索推进，线索推进。"

    assert "简短公开原因" in detect_template_phrases(template_text)
    assert "repeated_线索推进" in detect_template_phrases(template_text)
    assert (
        spectator_prose_quality_label(template_text, has_public_context=False)
        == SPECTATOR_TOO_TEMPLATE
    )


def test_preview_json_and_markdown_include_observer_narration(tmp_path: Path) -> None:
    artifacts = _generate_preview(tmp_path)
    run_payload = json.loads(artifacts.run_json.read_text(encoding="utf-8"))
    preview_markdown = artifacts.preview_md.read_text(encoding="utf-8")

    assert run_payload["observer_narration"]["spectator_readability_label"]
    assert run_payload["observer_narration_summary_zh"]
    assert "Observer narration / 观战叙事" in preview_markdown
    assert "spectator_readability_label" in preview_markdown
    assert "round_observer_beats" in preview_markdown


def test_report_html_includes_observer_narration_section(tmp_path: Path) -> None:
    artifacts = _generate_preview(tmp_path)
    output = tmp_path / "report" / "generated-provider-full-auto-report.html"
    code = _run_report(artifacts, output)

    html = output.read_text(encoding="utf-8")
    assert code == 0
    assert "Observer narration / 观战叙事" in html
    assert "observer_narration_summary_zh" in html
    assert "spectator-readable" in html


def test_replay_viewer_includes_observer_narration_section(tmp_path: Path) -> None:
    artifacts = _generate_preview(tmp_path)
    output_html = tmp_path / "viewer" / "generated-full-auto-replay-viewer.html"
    output_md = tmp_path / "viewer" / "generated-full-auto-replay-viewer.md"
    code = _run_replay_viewer(artifacts, output_html, output_md)

    html = output_html.read_text(encoding="utf-8")
    markdown = output_md.read_text(encoding="utf-8")
    assert code == 0
    assert "Observer narration / 观战叙事" in html
    assert "Observer narration / 观战叙事" in markdown
    assert "highlighted_npc_claim_moments" in html
    assert "highlighted_clue_graph_moments" in markdown


def test_source_has_no_runtime_provider_or_authoritative_imports() -> None:
    source = Path("src/coc_runner/application/ai_sandbox_observer_narration.py").read_text(
        encoding="utf-8"
    )

    forbidden = (
        "import subprocess",
        "from subprocess",
        "Popen(",
        "ollama serve",
        "llama.cpp",
        "FastAPI(",
        "data/coc_runner.db",
        "review_service",
        "approve(",
        "table_loop_service",
    )
    for marker in forbidden:
        assert marker not in source


class PreviewArtifacts:
    def __init__(self, *, run_json: Path, preview_md: Path, summary_md: Path) -> None:
        self.run_json = run_json
        self.preview_md = preview_md
        self.summary_md = summary_md


def _generate_preview(tmp_path: Path) -> PreviewArtifacts:
    output_dir = tmp_path / "preview"
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_provider_full_auto_preview(
        [
            "--sample",
            "generated-fog-hotel-full-auto",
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
        run_json=Path(payload["json_path"]),
        preview_md=Path(payload["preview_path"]),
        summary_md=Path(payload["summary_path"]),
    )


def _run_report(artifacts: PreviewArtifacts, output: Path) -> int:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_provider_full_auto_report_html(
        [
            "--run-json",
            str(artifacts.run_json),
            "--preview-md",
            str(artifacts.preview_md),
            "--summary-md",
            str(artifacts.summary_md),
            "--output",
            str(output),
            *REPORT_FLAGS,
        ],
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    return code


def _run_replay_viewer(
    artifacts: PreviewArtifacts,
    output_html: Path,
    output_md: Path,
) -> int:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_full_auto_replay_viewer(
        [
            "--run-json",
            str(artifacts.run_json),
            "--preview-md",
            str(artifacts.preview_md),
            "--summary-md",
            str(artifacts.summary_md),
            "--output-html",
            str(output_html),
            "--output-md",
            str(output_md),
            *VIEWER_FLAGS,
        ],
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    return code


def _public_safe_run_payload() -> dict[str, object]:
    return {
        "variant": "locked-museum",
        "round_battle_logs": [
            {
                "round_index": 1,
                "round_battle_log_summary": "The team compared archive labels.",
                "round_battle_log_summary_zh": "调查员把展签与档案编号对上了。",
                "round_key_actions": ["investigator-1 questioned the curator"],
                "round_next_hook": "The security log points to a sealed gallery.",
                "round_next_hook_zh": "保安日志把矛头指向封闭展厅。",
            },
            {
                "round_index": 2,
                "round_battle_log_summary": "The curator's statement shifted.",
                "round_battle_log_summary_zh": "馆长的说法开始前后不一。",
                "round_key_actions": ["investigator-2 inspected the mechanism"],
                "round_next_hook": "The hidden latch still needs proof.",
                "round_next_hook_zh": "隐藏机关仍需要证据闭环。",
            },
        ],
        "timeline": [
            {
                "round_index": 1,
                "actor_role": "player",
                "actor_id": "investigator-1",
                "action_intent": "interrogate_witness",
                "action_intent_zh": "追问证词",
                "turn_readable_summary_zh": "记者追问馆长的时间线。",
                "scene_progression_tag": "witness_pressure",
                "scene_progression_tag_zh": "证词压力",
            }
        ],
        "npc_claim_memory": {
            "npc_claim_threads": [
                {
                    "source_round": 1,
                    "npc_display_name": "馆长林女士",
                    "claim_status": "contested",
                    "claim_status_zh": "待核实",
                    "claim_summary": "The curator denies opening the case.",
                    "claim_summary_zh": "馆长否认自己打开过展柜。",
                    "related_clue": "security-log",
                }
            ]
        },
        "clue_graph_consistency": {
            "clue_edges": [
                {
                    "source_round": 2,
                    "relation_type": "supports_npc_claim",
                    "relation_summary": "The log partially supports the curator.",
                    "relation_summary_zh": "保安日志部分支持馆长说法。",
                    "from_clue_id": "security-log",
                    "to_target_type": "npc_claim",
                }
            ]
        },
    }
