from __future__ import annotations

import json
from pathlib import Path

from coc_runner.application.ai_sandbox_gui_observer_playback import (
    build_observer_playback_summary,
    render_observer_playback_text,
)
from coc_runner.application.ai_sandbox_gui_progress_summary import (
    GAMEPLAY_EVAL_JSON_NAME,
    HTML_REPORT_NAME,
    LAUNCHER_STATUS_JSON_NAME,
    PREVIEW_MD_NAME,
    REPLAY_VIEWER_HTML_NAME,
    RUN_JSON_NAME,
    GuiProgressSummary,
    build_gui_progress_summary,
)


def test_playback_helper_builds_summary_from_progress_summary_fixture(
    tmp_path: Path,
) -> None:
    progress = build_gui_progress_summary(
        _completed_output(tmp_path),
        project_root=tmp_path,
    )

    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    assert playback.run_state == "completed"
    assert playback.public_safe is True
    assert playback.dev_only is True
    assert playback.not_authoritative is True


def test_playback_helper_includes_timeline_items(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "Run started" in playback.timeline_items
    assert "Fog Hotel completed" in playback.timeline_items


def test_playback_helper_includes_selected_timeline_detail(tmp_path: Path) -> None:
    playback = _playback(tmp_path, selected_timeline_index=0)

    assert playback.selected_timeline_index == 0
    assert "Round 1 witness pressure" in playback.selected_timeline_detail


def test_playback_helper_includes_observer_narration_summary(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "Investigators pressed the witness" in playback.observer_narration_summary
    assert "调查员追问证词" in playback.observer_narration_summary_zh


def test_playback_helper_includes_round_beats(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "Round 1 witness pressure" in playback.round_beats


def test_playback_helper_includes_investigator_highlights(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "journalist compared the ledger" in playback.investigator_action_highlights


def test_playback_helper_includes_npc_claim_highlights(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "librarian contradicted the guard" in playback.npc_claim_highlights


def test_playback_helper_includes_clue_graph_highlights(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "wet footprint links to archive desk" in playback.clue_graph_highlights


def test_playback_helper_includes_safe_artifact_links(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "preview_md" in playback.safe_artifact_links
    assert "replay_viewer_html" in playback.safe_artifact_links
    assert "html_report" in playback.safe_artifact_links


def test_playback_helper_rejects_unsafe_paths(tmp_path: Path) -> None:
    progress = GuiProgressSummary(
        run_state="completed",
        elapsed_seconds=0,
        current_milestone="Run completed / 跑团完成",
        timeline_items=("Run started",),
        safe_to_open_paths={
            "remote": "https://example.com/report.html",
            "outside": str(tmp_path.parent / "outside.html"),
        },
    )

    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    assert playback.safe_artifact_links == {}


def test_playback_helper_does_not_include_raw_provider_body(tmp_path: Path) -> None:
    rendered = _forbidden_rendered(tmp_path)

    assert "raw_provider_body" not in rendered


def test_playback_helper_does_not_include_raw_model_output(tmp_path: Path) -> None:
    rendered = _forbidden_rendered(tmp_path)

    assert "raw_model_output" not in rendered


def test_playback_helper_does_not_include_private_notes(tmp_path: Path) -> None:
    rendered = _forbidden_rendered(tmp_path)

    assert "private_notes" not in rendered


def test_playback_helper_does_not_include_secret_state_refs(tmp_path: Path) -> None:
    rendered = _forbidden_rendered(tmp_path)

    assert "secret_state_refs" not in rendered


def test_playback_render_contains_required_gui_labels(tmp_path: Path) -> None:
    text = render_observer_playback_text(_playback(tmp_path))

    assert "Observer Playback / 观战回放" in text
    assert "Timeline / 时间线" in text
    assert "Selected Beat / 当前片段" in text
    assert "Investigator Highlights / 调查员高光" in text
    assert "NPC Claim Highlights / NPC 证词高光" in text
    assert "Clue Highlights / 线索高光" in text
    assert "Narration / 观战叙事" in text
    assert "public_safe=true" in text
    assert "not_authoritative=true" in text
    assert "spectator_prose_quality_label=" in text


def test_playback_render_uses_polished_observer_prose(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"] = {
        "spectator_readability_label": "spectator-readable",
        "observer_narration_summary_zh": (
            "行动原因：简短公开原因。线索推进，线索推进。"
        ),
        "round_observer_beats": [
            {
                "round_index": 1,
                "beat_zh": "第 1 轮：行动原因：简短公开原因。线索推进，线索推进。",
                "key_actions": ["ask_npc", "inspect_scene"],
                "next_hook_zh": "继续追问图书管理员的证词矛盾。",
            }
        ],
        "highlighted_investigator_actions": [
            {
                "actor_id": "investigator-1",
                "action_intent": "ask_npc",
                "action_intent_zh": "询问 NPC",
                "scene_progression_tag_zh": "证词与湿脚印",
                "summary": (
                    "investigator-1 选择询问 NPC，行动原因：简短公开原因；"
                    "场景推进到线索推进。"
                ),
            }
        ],
        "highlighted_npc_claim_moments": [
            {
                "npc_display_name": "图书管理员",
                "claim_status_zh": "待核实",
                "related_clue": "wet-footprint",
                "summary": "行动原因：简短公开原因。线索推进，线索推进。",
            }
        ],
        "highlighted_clue_graph_moments": [
            {
                "relation_type": "challenges",
                "from_clue_id": "wet-footprint",
                "summary": "公开线索关系挑战 NPC 说法。",
            }
        ],
        "next_scene_hook": "继续追问图书管理员的证词矛盾。",
    }
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    text = render_observer_playback_text(playback)

    assert "简短公开原因" not in text
    assert "线索推进，线索推进" not in text
    assert "investigator-1" in text
    assert "询问 NPC" in text
    assert "图书管理员" in text
    assert "wet-footprint" in text
    assert "继续追问图书管理员的证词矛盾" in text
    assert "spectator_prose_quality_label=" in text
    assert "raw_provider_body" not in text
    assert "raw_model_output" not in text
    assert "private_notes" not in text
    assert "secret_state_refs" not in text


def test_playback_render_normalizes_sentence_join_punctuation(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"] = {
        "spectator_readability_label": "spectator-readable",
        "observer_prose_summary_zh": (
            "下一幕可继续追问：继续比对investigator 的证词"
        ),
        "round_observer_beats": [
            {
                "round_index": 1,
                "beat_zh": (
                    "第 1 轮：KP 回应：frame_scene。行动原因：简短公开原因。。"
                ),
                "key_actions": ["ask_npc"],
                "next_hook_zh": "继续比对investigator 的证词。",
            }
        ],
        "highlighted_investigator_actions": [
            {
                "actor_id": "investigator-1",
                "action_intent_zh": "询问 NPC",
                "scene_progression_tag_zh": "线索推进",
                "summary": (
                    "investigator-1 选择询问 NPC，行动原因：简短公开原因；"
                    "场景推进到线索推进。"
                ),
            }
        ],
        "highlighted_npc_claim_moments": [
            {
                "npc_display_name": "图书管理员",
                "claim_status_zh": "待核实",
                "related_clue": "wet-footprint",
                "summary": "行动原因：简短公开原因。",
            }
        ],
        "highlighted_clue_graph_moments": [
            {
                "relation_type": "supports",
                "from_clue_id": "wet-footprint",
                "summary": "公开线索关系支持 NPC 说法。",
            }
        ],
        "next_scene_hook": "继续比对investigator 的证词。",
    }
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    text = render_observer_playback_text(playback)

    assert "，；" not in text
    assert "。。" not in text
    assert "比对investigator" not in text
    assert "。KP" not in text


def test_playback_render_prefers_human_labels_and_keeps_machine_clue_ids(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"] = {
        "spectator_readability_label": "spectator-readable",
        "round_observer_beats": [
            {
                "round_index": 1,
                "beat_zh": "夜班柜员 的说法和 wet-footprint 的关系需要核对。",
                "key_actions": ["ask_npc"],
            }
        ],
        "highlighted_npc_claim_moments": [
            {
                "npc_display_name": "夜班柜员",
                "claim_status_zh": "待核实",
                "related_clue": "wet-footprint",
                "summary": "行动原因：简短公开原因。",
            }
        ],
        "highlighted_clue_graph_moments": [
            {
                "relation_type": "challenges",
                "from_clue_id": "wet-footprint",
                "clue_label_zh": "潮湿脚印",
                "summary": "公开线索关系挑战 NPC 说法。",
            }
        ],
        "next_scene_hook": "下一轮继续核对夜班柜员的说法。",
    }
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    text = render_observer_playback_text(playback)
    payload_text = json.dumps(playback.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "夜班柜员 的说法" not in text
    assert "夜班柜员的" in text
    assert "潮湿脚印" in text
    assert "wet-footprint 的" not in text
    assert "wet-footprint" in payload_text
    assert text.count("下一轮") == 1
    assert "下一幕" not in text
    assert "\n\n" in text


def _playback(
    tmp_path: Path,
    *,
    selected_timeline_index: int = 0,
):
    progress = build_gui_progress_summary(
        _completed_output(tmp_path),
        project_root=tmp_path,
    )
    return build_observer_playback_summary(
        progress,
        selected_timeline_index=selected_timeline_index,
        project_root=tmp_path,
    )


def _forbidden_rendered(tmp_path: Path) -> str:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["raw_provider_body"] = "secret"
    payload["raw_model_output"] = "secret"
    payload["observer_narration"]["observer_narration_summary"] = "private_notes"
    payload["highlighted_clue_graph_moments"] = ["secret_state_refs"]
    run_path.write_text(json.dumps(payload), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    return json.dumps(playback.as_payload(), ensure_ascii=False, sort_keys=True)


def _completed_output(tmp_path: Path) -> Path:
    output_dir = tmp_path / "run"
    output_dir.mkdir()
    variant_dirs = [
        output_dir / "fog-hotel",
        output_dir / "locked-museum",
        output_dir / "midnight-train",
    ]
    for variant_dir in variant_dirs:
        variant_dir.mkdir()
    for artifact_name in (PREVIEW_MD_NAME, REPLAY_VIEWER_HTML_NAME, HTML_REPORT_NAME):
        (variant_dirs[0] / artifact_name).write_text("safe", encoding="utf-8")
    (variant_dirs[0] / RUN_JSON_NAME).write_text(
        json.dumps(
            {
                "observer_narration": {
                    "spectator_readability_label": "spectator-readable",
                    "observer_narration_summary": "Investigators pressed the witness.",
                    "observer_narration_summary_zh": "调查员追问证词，观战节奏清晰。",
                    "round_observer_beats": [
                        {"summary": "Round 1 witness pressure"},
                        {"summary": "Round 2 clue comparison"},
                    ],
                    "highlighted_investigator_actions": [
                        {"summary": "journalist compared the ledger"}
                    ],
                    "highlighted_npc_claim_moments": [
                        {"summary": "librarian contradicted the guard"}
                    ],
                    "highlighted_clue_graph_moments": [
                        {"summary": "wet footprint links to archive desk"}
                    ],
                }
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    for variant_dir in variant_dirs[1:]:
        (variant_dir / RUN_JSON_NAME).write_text("{}", encoding="utf-8")
    launcher_payload = {
        "launcher_completed": True,
        "gameplay_eval_completed": True,
        "provider_preset": "ollama-generate",
        "provider_model": "qwen2.5:1.5b",
        "players": 2,
        "max_rounds": 3,
        "completed_runs": 3,
        "success_rate": 1.0,
        "stop_reason_counts": {"max_rounds_reached": 3},
        "overall_depth_label": "good-demo-investigation",
        "continuity_depth_label": "continuity-supported",
        "npc_memory_depth_label": "npc-memory-good-demo",
        "clue_graph_depth_label": "clue-graph-good-demo",
        "artifact_paths": {
            "variant_outputs": [str(path) for path in variant_dirs],
        },
    }
    eval_payload = {
        "ok": True,
        "completed_runs": 3,
        "success_rate": 1.0,
        "variant_results": [
            {
                "variant": "fog-hotel",
                "max_rounds_reached": True,
                "stop_reason": "max_rounds_reached",
            },
            {
                "variant": "locked-museum",
                "max_rounds_reached": True,
                "stop_reason": "max_rounds_reached",
            },
            {
                "variant": "midnight-train",
                "max_rounds_reached": True,
                "stop_reason": "max_rounds_reached",
            },
        ],
    }
    (output_dir / LAUNCHER_STATUS_JSON_NAME).write_text(
        json.dumps(launcher_payload),
        encoding="utf-8",
    )
    (output_dir / GAMEPLAY_EVAL_JSON_NAME).write_text(
        json.dumps(eval_payload),
        encoding="utf-8",
    )
    return output_dir
