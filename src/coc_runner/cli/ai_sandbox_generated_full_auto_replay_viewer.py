from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_cyber_cricket_telemetry import (
    build_cyber_cricket_telemetry,
)
from coc_runner.application.ai_sandbox_display_locale import display_locale_payload
from coc_runner.application.ai_sandbox_observer_narration import (
    build_observer_narration,
)


REQUIRED_ACK_FLAGS = {
    "sandbox_only_ack": "--sandbox-only-ack",
    "artifact_only_ack": "--artifact-only-ack",
    "non_authoritative_ack": "--non-authoritative-ack",
    "no_db_write": "--no-db-write",
    "no_real_provider": "--no-real-provider",
    "no_review_enqueue": "--no-review-enqueue",
    "no_canonical_mutation": "--no-canonical-mutation",
    "no_table_loop": "--no-table-loop",
}

FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)

MISLEADING_PHRASES = (
    "real provider started",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "DB write completed",
    "production route enabled",
    "KP-only truth raw",
    "player-private raw",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only replay/observer viewer for generated full-auto AI "
            "Sandbox artifacts. It reads explicit run JSON and Markdown files "
            "only; it never calls providers, routes, DB services, review, or "
            "canonical mutation paths."
        )
    )
    parser.add_argument("--run-json", required=True)
    parser.add_argument("--preview-md", required=True)
    parser.add_argument("--summary-md", required=True)
    parser.add_argument("--output-html", required=True)
    parser.add_argument("--output-md", required=True)
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-real-provider", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run_ai_sandbox_generated_full_auto_replay_viewer(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    args = build_parser().parse_args(list(argv) if argv is not None else None)

    missing_ack = _missing_required_ack(args)
    if missing_ack:
        _write_error(
            errors,
            "generated_full_auto_replay_viewer_missing_ack",
            f"Missing required boundary acknowledgement: {missing_ack}",
            missing_ack,
        )
        return 2

    paths = {
        "run_json": Path(args.run_json),
        "preview_md": Path(args.preview_md),
        "summary_md": Path(args.summary_md),
        "output_html": Path(args.output_html),
        "output_md": Path(args.output_md),
    }
    invalid_path = _validate_paths(paths)
    if invalid_path is not None:
        _write_error(
            errors,
            "generated_full_auto_replay_viewer_invalid_path",
            invalid_path[0],
            invalid_path[1],
        )
        return 2

    try:
        run_payload = json.loads(paths["run_json"].read_text(encoding="utf-8"))
        preview_markdown = paths["preview_md"].read_text(encoding="utf-8")
        summary_markdown = paths["summary_md"].read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError) as exc:
        _write_error(
            errors,
            "generated_full_auto_replay_viewer_input_read_failed",
            str(exc),
            "input",
        )
        return 2

    unsafe_input = _scan_forbidden_text(
        json.dumps(run_payload, ensure_ascii=False, sort_keys=True),
        preview_markdown,
        summary_markdown,
    )
    if unsafe_input is not None:
        _write_error(
            errors,
            "generated_full_auto_replay_viewer_input_unsafe",
            unsafe_input,
            "input",
        )
        return 2

    html_text = render_replay_viewer_html(
        run_payload=run_payload,
        preview_markdown=preview_markdown,
        summary_markdown=summary_markdown,
    )
    markdown_text = render_replay_viewer_markdown(
        run_payload=run_payload,
        preview_markdown=preview_markdown,
        summary_markdown=summary_markdown,
    )
    unsafe_output = _scan_forbidden_text(html_text, markdown_text)
    if unsafe_output is not None:
        _write_error(
            errors,
            "generated_full_auto_replay_viewer_output_unsafe",
            unsafe_output,
            "output",
        )
        return 2

    paths["output_html"].parent.mkdir(parents=True, exist_ok=True)
    paths["output_md"].parent.mkdir(parents=True, exist_ok=True)
    paths["output_html"].write_text(html_text, encoding="utf-8")
    paths["output_md"].write_text(markdown_text, encoding="utf-8")
    _write_json(
        output,
        {
            "ok": True,
            "html_path": str(paths["output_html"]),
            "markdown_path": str(paths["output_md"]),
            "display_locale": _locale_metadata(run_payload)["display_locale"],
            "language_preference": _locale_metadata(run_payload)["language_preference"],
            "localized_copy_profile": _locale_metadata(run_payload)[
                "localized_copy_profile"
            ],
            "run_id": run_payload.get("run_id"),
            "stop_reason": run_payload.get("stop_reason"),
            "run_fingerprint": run_payload.get("run_fingerprint"),
            "timeline_count": len(run_payload.get("timeline") or ()),
            "rule_cue_count": (run_payload.get("rule_cue_summary") or {}).get(
                "cue_count", 0
            ),
            "real_provider_touched": False,
            "raw_provider_body_persisted": False,
            "db_written": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "table_loop_used": False,
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_generated_full_auto_replay_viewer(argv)


def render_replay_viewer_html(
    *,
    run_payload: Mapping[str, Any],
    preview_markdown: str,
    summary_markdown: str,
) -> str:
    roster = run_payload.get("party_roster") or ()
    timeline = run_payload.get("timeline") or ()
    observer_summary = run_payload.get("observer_summary") or {}
    variant_behavior = run_payload.get("variant_behavior_summary") or {}
    rule_cue_summary = run_payload.get("rule_cue_summary") or {}
    clue_progression = rule_cue_summary.get("clue_progression") or {}
    battle_log = run_payload.get("battle_log_summary") or {}
    round_battle_logs = run_payload.get("round_battle_logs") or ()
    operator_highlights = run_payload.get("operator_replay_highlights") or ()
    handoff_notes = run_payload.get("operator_handoff_notes_zh") or ()
    attention_items = run_payload.get("operator_attention_items_zh") or ()
    action_semantics = run_payload.get("action_semantics_summary") or {}
    ledger = run_payload.get("investigation_continuity_ledger") or {}
    ledger_counts = run_payload.get("ledger_item_counts") or {}
    npc_claim_memory = run_payload.get("npc_claim_memory") or {}
    clue_graph = run_payload.get("clue_graph_consistency") or {}
    ledger_updates = run_payload.get("ledger_updates_by_round") or ()
    npc_claim_memory = run_payload.get("npc_claim_memory") or {}
    clue_graph = run_payload.get("clue_graph_consistency") or {}
    observer_narration = run_payload.get("observer_narration") or build_observer_narration(
        run_payload
    )
    telemetry = run_payload.get("cyber_cricket_telemetry") or build_cyber_cricket_telemetry(
        run_payload,
        replay_viewer_generated=True,
    )
    locale_metadata = _locale_metadata(run_payload)
    real_provider_success = run_payload.get("real_provider_success") is True
    parts = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>回放 / 观察者视图 · Generated Full-Auto Replay Viewer</title>",
        "<style>",
        _css(),
        "</style>",
        "</head>",
        "<body>",
        '<main class="viewer">',
        '<section class="hero">',
        '<p class="eyebrow">塞博斗蛐蛐预览 · Cyber-cricket observer view</p>',
        "<h1>回放 / 观察者视图 · Generated Full-Auto Replay Viewer</h1>",
        "<p>Standalone observer view for a generated full-auto AI Sandbox run.</p>",
        "<p>这是一个本地开发用预览，不会写入正式跑团状态。"
        "所有结果都是 artifact-only，需要人工审阅后才能用于正式交接。</p>",
        '<div class="badge-row">',
        _badge("沙盒限定"),
        _badge("仅 artifact 输出"),
        _badge("非权威状态"),
        _badge("不写 DB"),
        _badge("不调用真实 provider" if not real_provider_success else "仅调用 operator 授权的 localhost provider"),
        _badge("不入队 review"),
        _badge("不修改 canonical state"),
        _badge("不调用 table-loop"),
        _badge("交接前需要人工审阅"),
        *(
            (
                _badge("Real provider success"),
                _badge("真实 provider 已跑通"),
                _badge(_provider_runtime_label(run_payload)),
                _badge(str(run_payload.get("provider_model") or "")),
                _badge(str(run_payload.get("stop_reason") or "")),
            )
            if real_provider_success
            else ()
        ),
        _badge("Sandbox only"),
        _badge("Artifact-only"),
        _badge("Not authoritative"),
        _badge("No DB write"),
        _badge("No real provider call during rendering" if real_provider_success else "No real provider"),
        _badge("No review enqueue"),
        _badge("No canonical mutation"),
        _badge("No table-loop"),
        _badge("Requires human review for handoff"),
        "</div>",
        "<p class=\"technical-flags\">display_locale="
        f"{_e(locale_metadata['display_locale'])} · language_preference="
        f"{_e(locale_metadata['language_preference'])} · localized_copy_profile="
        f"{_e(locale_metadata['localized_copy_profile'])} · mock_provider · not_authoritative · "
        "canonical_state_mutated=false · provider_preset · variant_fingerprint</p>",
        "</section>",
        *(_real_provider_success_panel(run_payload) if real_provider_success else ()),
        '<section class="panel">',
        "<h2>自动生成调查员队伍 / AI KP + AI PL roster</h2>",
        '<div class="roster">',
        *(_actor_card(actor) for actor in roster),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>Operator replay highlights / 回放高亮</h2>",
        '<div class="cards">',
        *(_operator_highlight_card(item) for item in operator_highlights),
        "</div>",
        '<dl class="summary-grid">',
        _row("operator_highlights_present", run_payload.get("operator_highlights_present")),
        _row("handoff_notes_present", run_payload.get("handoff_notes_present")),
        _row("operator_attention_item_count", run_payload.get("operator_attention_item_count")),
        _row("交接注意点", " / ".join(str(item) for item in handoff_notes)),
        _row("operator attention items", " / ".join(str(item) for item in attention_items)),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>Observer narration / 观战叙事</h2>",
        '<div class="cards">',
        _card(
            str(observer_narration.get("spectator_readability_label") or ""),
            str(observer_narration.get("observer_narration_summary_zh") or ""),
        ),
        _card(
            "Next scene hook / 下一幕悬念",
            str(observer_narration.get("next_scene_hook") or ""),
        ),
        "</div>",
        '<dl class="summary-grid">',
        _row("observer_narration_summary", observer_narration.get("observer_narration_summary")),
        _row("observer_narration_summary_zh", observer_narration.get("observer_narration_summary_zh")),
        _row("round_observer_beats", len(observer_narration.get("round_observer_beats") or ())),
        _row("highlighted_investigator_actions", len(observer_narration.get("highlighted_investigator_actions") or ())),
        _row("highlighted_npc_claim_moments", len(observer_narration.get("highlighted_npc_claim_moments") or ())),
        _row("highlighted_clue_graph_moments", len(observer_narration.get("highlighted_clue_graph_moments") or ())),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>逐轮战报 / Battle-log summary</h2>",
        '<dl class="summary-grid">',
        _row("battle_log_summary_present", battle_log.get("battle_log_summary_present")),
        _row("round_next_hook_present", battle_log.get("round_next_hook_present")),
        _row("可读回放摘要 / battle-log profile", battle_log.get("battle_log_profile_zh")),
        _row("battle-log profile", battle_log.get("battle_log_profile")),
        "</dl>",
        '<div class="cards">',
        *(_battle_log_card(row) for row in round_battle_logs),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>Investigation continuity ledger / 调查连续性账本</h2>",
        '<dl class="summary-grid">',
        _row("ledger_context_included", str(bool(run_payload.get("ledger_context_included"))).lower()),
        _row("ledger_public_safe", str(bool(run_payload.get("ledger_public_safe"))).lower()),
        _row("NPC 说法", ledger_counts.get("npc_claim")),
        _row("线索线", ledger_counts.get("clue_thread")),
        _row("未解问题", ledger_counts.get("open_question")),
        _row("可能矛盾", ledger_counts.get("possible_contradiction")),
        _row("下一调查优先级", ledger_counts.get("next_priority")),
        _row("last_round_summary", ledger.get("last_round_summary")),
        "</dl>",
        '<div class="cards">',
        *(_ledger_item_card(item, "NPC 说法") for item in (ledger.get("npc_claims") or ())[:2]),
        *(_ledger_item_card(item, "线索线") for item in (ledger.get("clue_threads") or ())[:2]),
        *(_ledger_item_card(item, "未解问题") for item in (ledger.get("open_questions") or ())[:2]),
        *(_ledger_item_card(item, "可能矛盾") for item in (ledger.get("suspected_contradictions") or ())[:2]),
        *(_ledger_item_card(item, "下一调查优先级") for item in (ledger.get("next_investigation_priorities") or ())[:2]),
        "</div>",
        "<h3>round-by-round ledger updates</h3>",
        '<dl class="summary-grid">',
        *(
            _row(
                f"round {row.get('round_index')}",
                (
                    f"open_questions={row.get('open_question_count')} · "
                    f"possible_contradictions={row.get('possible_contradiction_count')} · "
                    f"clue_threads={row.get('clue_thread_count')}"
                ),
            )
            for row in ledger_updates
            if isinstance(row, Mapping)
        ),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>NPC claim memory / NPC 说法记忆</h2>",
        '<dl class="summary-grid">',
        _row("npc_claim_memory_version", npc_claim_memory.get("npc_claim_memory_version")),
        _row("npc_claim_context_included", str(bool(run_payload.get("npc_claim_context_included"))).lower()),
        _row("npc_claim_memory_public_safe", str(bool(run_payload.get("npc_claim_memory_public_safe"))).lower()),
        _row("Named NPCs / 具名 NPC", run_payload.get("named_npc_count")),
        _row("NPC claims / NPC 说法", run_payload.get("npc_claim_count_total")),
        _row("NPC follow-up / NPC 追问", run_payload.get("npc_claim_followup_count")),
        _row("Possible NPC contradictions / NPC 可能矛盾", run_payload.get("npc_claim_possible_contradiction_count")),
        "</dl>",
        '<div class="cards">',
        *(_npc_memory_card(item) for item in (npc_claim_memory.get("named_npcs") or ())[:3]),
        *(_npc_claim_card(item) for item in (npc_claim_memory.get("npc_claim_threads") or ())[:3]),
        *(_npc_contradiction_card(item) for item in (npc_claim_memory.get("possible_npc_contradictions") or ())[:2]),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>Clue graph consistency / 线索图一致性</h2>",
        '<dl class="summary-grid">',
        _row("clue_graph_version", clue_graph.get("clue_graph_version")),
        _row("clue_graph_context_included", str(bool(run_payload.get("clue_graph_context_included"))).lower()),
        _row("clue_graph_public_safe", str(bool(run_payload.get("clue_graph_public_safe"))).lower()),
        _row("Clue nodes / 线索节点", run_payload.get("clue_node_count")),
        _row("Clue dependencies / 线索依赖", run_payload.get("clue_edge_count")),
        _row("Supports / challenges NPC claims / 支持 / 挑战 NPC 说法", f"{run_payload.get('npc_claim_support_edge_count', 0)} / {run_payload.get('npc_claim_challenge_edge_count', 0)}"),
        _row("Unresolved clue links / 未解线索关联", run_payload.get("open_question_clue_link_count")),
        _row("orphan_clue_count", run_payload.get("orphan_clue_count")),
        "</dl>",
        '<div class="cards">',
        *(_clue_node_card(item) for item in (clue_graph.get("clue_nodes") or ())[:3]),
        *(_clue_edge_card(item) for item in (clue_graph.get("clue_edges") or ())[:3]),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>逐轮时间线 / Round-by-round timeline</h2>",
        '<ol class="timeline">',
        *(_timeline_row(event) for event in timeline),
        "</ol>",
        "</section>",
        '<section class="panel">',
        "<h2>观察者摘要 / Observer summary</h2>",
        '<dl class="summary-grid">',
        _row("variant", run_payload.get("variant")),
        _row("seed", run_payload.get("seed")),
        _row("display_locale", locale_metadata["display_locale"]),
        _row("language_preference", locale_metadata["language_preference"]),
        _row("localized_copy_profile", locale_metadata["localized_copy_profile"]),
        _row("variant fingerprint", run_payload.get("variant_fingerprint")),
        _row("Stop reason", run_payload.get("stop_reason")),
        _row("real_provider_success", str(bool(run_payload.get("real_provider_success"))).lower()),
        _row("provider_preset", run_payload.get("provider_preset")),
        _row("provider_model", run_payload.get("provider_model")),
        _row("provider_base_url_host", run_payload.get("provider_base_url_host")),
        _row("observer report id", observer_summary.get("report_id")),
        _row("timeline count", run_payload.get("timeline_count")),
        _row("memory count", run_payload.get("memory_count")),
        _row("consequence count", run_payload.get("consequence_count")),
        _row("Run fingerprint", run_payload.get("run_fingerprint")),
        _row("generation fingerprint", run_payload.get("generation_fingerprint")),
        _row("integrated fingerprint", run_payload.get("integrated_fingerprint")),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>Local scenario pack / 本地团本 JSON</h2>",
        '<dl class="summary-grid">',
        _row("local_scenario_pack_used", str(bool(run_payload.get("local_scenario_pack_used"))).lower()),
        _row("scenario_pack_id", run_payload.get("scenario_pack_id")),
        _row("Scenario title", run_payload.get("scenario_pack_title")),
        _row("Scenario summary", run_payload.get("scenario_pack_summary")),
        _row("Locations", run_payload.get("scenario_pack_location_count")),
        _row("Location labels", run_payload.get("scenario_pack_location_labels")),
        _row("Location labels zh-CN", run_payload.get("scenario_pack_location_labels_zh")),
        _row("NPCs", run_payload.get("scenario_pack_npc_count")),
        _row("NPC labels", run_payload.get("scenario_pack_npc_labels")),
        _row("NPC labels zh-CN", run_payload.get("scenario_pack_npc_labels_zh")),
        _row("Clue seeds", run_payload.get("scenario_pack_clue_seed_count")),
        _row("Clue seed labels", run_payload.get("scenario_pack_clue_seed_labels")),
        _row("Clue seed labels zh-CN", run_payload.get("scenario_pack_clue_seed_labels_zh")),
        _row("scenario_pack_public_safe", str(bool(run_payload.get("scenario_pack_public_safe"))).lower()),
        _row("scenario_pack_not_authoritative", str(bool(run_payload.get("scenario_pack_not_authoritative"))).lower()),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>Variant behavior summary</h2>",
        '<dl class="summary-grid">',
        _row("Behavior label", variant_behavior.get("behavior_label")),
        _row("summary", variant_behavior.get("summary")),
        _row("KP pacing", variant_behavior.get("kp_pacing_label")),
        _row("Pressure type", variant_behavior.get("pressure_type")),
        _row("Scenario focus", ", ".join(str(item) for item in variant_behavior.get("scenario_focus_labels", ()))),
        _row("Party archetypes", ", ".join(str(item) for item in variant_behavior.get("party_archetype_labels", ()))),
        _row("Rule cue profile", ", ".join(str(item) for item in variant_behavior.get("rule_cue_profile", ()))),
        _row("Clue progression labels", ", ".join(str(item) for item in variant_behavior.get("clue_progression_labels", ()))),
        _row("Variant behavior fingerprint", variant_behavior.get("variant_behavior_fingerprint")),
        "</dl>",
        "</section>",
        '<section class="panel rule-cues">',
        "<h2>CoC 规则提示 / CoC rule cue summary</h2>",
        '<div class="cards">',
        _card("Dice/SAN/combat cue cards", "Artifact-only cues for keeper review."),
        _card("Non-authoritative warning", "No dice result or canonical rule mutation."),
        "</div>",
        '<dl class="summary-grid">',
        _row("cue count", rule_cue_summary.get("cue_count")),
        _row("cue types", ", ".join(str(item) for item in rule_cue_summary.get("cue_types", ()))),
        _row("cue stop reason", rule_cue_summary.get("stop_reason")),
        _row("rule cue fingerprint", rule_cue_summary.get("rule_cue_fingerprint")),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>行动语义 / Action semantics</h2>",
        '<dl class="summary-grid">',
        _row("has_action_semantics", str(bool(action_semantics.get("has_action_semantics"))).lower()),
        _row("AI PL action intents", _distribution_label(action_semantics.get("action_intent_distribution"))),
        _row("AI KP response types", _distribution_label(action_semantics.get("keeper_response_distribution"))),
        _row("Scene progression tags", _distribution_label(action_semantics.get("scene_progression_distribution"))),
        _row("Action choice reason / 行动选择原因", _first_timeline_reason(timeline)),
        _row("Action coherence / 行动连贯性", action_semantics.get("action_coherence_score")),
        _row("player_action_diversity_count", action_semantics.get("player_action_diversity_count")),
        _row("scene_progression_count", action_semantics.get("scene_progression_count")),
        _row("action_repetition_count", action_semantics.get("action_repetition_count")),
        _row("action_diversity_score", action_semantics.get("action_diversity_score")),
        _row("action_coherence_score", action_semantics.get("action_coherence_score")),
        _row("action coherence score", action_semantics.get("action_coherence_score")),
        _row("variant_action_profile_match", str(bool(action_semantics.get("variant_action_profile_match"))).lower()),
        _row("previous_turn_link_present", str(bool(action_semantics.get("previous_turn_link_present"))).lower()),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>塞博斗蛐蛐可看性指标 / Cyber-cricket telemetry</h2>",
        '<dl class="summary-grid">',
        _row("viewer_readiness_score", telemetry.get("viewer_readiness_score")),
        _row("run_quality_label", telemetry.get("run_quality_label")),
        _row("diagnostic label zh-CN", telemetry.get("run_quality_label_zh")),
        _row("可看性说明 / viewer_readiness_explanation", telemetry.get("viewer_readiness_explanation")),
        _row("质量标签原因 / quality_label_reason", telemetry.get("quality_label_reason")),
        _row("建议关注点 / recommended_operator_attention", telemetry.get("recommended_operator_attention")),
        _row("逐轮推进 / round count", telemetry.get("round_count")),
        _row("actor turn count", telemetry.get("actor_turn_count")),
        _row("KP turn count", telemetry.get("kp_turn_count")),
        _row("player turn count", telemetry.get("player_turn_count")),
        _row("player_action_diversity_count", telemetry.get("player_action_diversity_count")),
        _row("scene_progression_count", telemetry.get("scene_progression_count")),
        _row("action_repetition_count", telemetry.get("action_repetition_count")),
        _row("action_diversity_score", telemetry.get("action_diversity_score")),
        _row("action_coherence_score", telemetry.get("action_coherence_score")),
        _row("variant_action_profile_match", str(bool(telemetry.get("variant_action_profile_match"))).lower()),
        _row("previous_turn_link_present", str(bool(telemetry.get("previous_turn_link_present"))).lower()),
        _row("battle_log_summary_present", str(bool(telemetry.get("battle_log_summary_present"))).lower()),
        _row("round_next_hook_present", str(bool(telemetry.get("round_next_hook_present"))).lower()),
        _row("operator_highlights_present", str(bool(telemetry.get("operator_highlights_present"))).lower()),
        _row("handoff_notes_present", str(bool(telemetry.get("handoff_notes_present"))).lower()),
        _row("operator_attention_item_count", telemetry.get("operator_attention_item_count")),
        _row("has_action_semantics", telemetry.get("has_action_semantics")),
        _row("provider call count", telemetry.get("provider_call_count")),
        _row("规则提示 / rule cue count", telemetry.get("rule_cue_count")),
        _row("线索推进 / clue discovered count", telemetry.get("clue_discovered_count")),
        _row("uncertain clue count", telemetry.get("uncertain_clue_count")),
        _row("npc reaction shift count", telemetry.get("npc_reaction_shift_count")),
        _row("观察者可读性 / observer summary present", telemetry.get("observer_summary_present")),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>线索推进 / Clue progression</h2>",
        '<dl class="summary-grid">',
        _row("discovered clue refs", ", ".join(str(item) for item in clue_progression.get("discovered_clue_refs", ()))),
        _row("uncertain clue refs", ", ".join(str(item) for item in clue_progression.get("uncertain_clue_refs", ()))),
        _row("remaining core clue count", clue_progression.get("remaining_core_clue_count")),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>Safety boundary</h2>",
        '<dl class="summary-grid">',
        _row("sandbox only", "true"),
        _row("artifact-only", "true"),
        _row("not authoritative", "true"),
        _row("DB written", "false"),
        _row("real provider touched", str(bool(run_payload.get("real_provider_touched"))).lower()),
        _row("review enqueued", "false"),
        _row("canonical state mutated", "false"),
        _row("table-loop used", "false"),
        _row("raw provider body persisted", "false"),
        _row("behavior memory updated", "false"),
        "</dl>",
        "</section>",
        '<section class="panel evidence">',
        "<h2>Source artifact excerpts</h2>",
        "<h3>preview markdown</h3>",
        f"<pre>{_e(preview_markdown)}</pre>",
        "<h3>summary markdown</h3>",
        f"<pre>{_e(summary_markdown)}</pre>",
        "</section>",
        "</main>",
        "</body>",
        "</html>",
    ]
    return "\n".join(parts)


def render_replay_viewer_markdown(
    *,
    run_payload: Mapping[str, Any],
    preview_markdown: str,
    summary_markdown: str,
) -> str:
    roster = "\n".join(
        f"- {actor.get('role')}: {actor.get('display_name')} (`{actor.get('actor_id')}`)"
        for actor in run_payload.get("party_roster") or ()
    ) or "- No roster persisted."
    timeline = "\n".join(
        (
            f"- Round {event.get('round_index')} · {event.get('actor_id')} · "
            f"{event.get('event_kind')} · {_timeline_semantic_label(event)} · "
            f"{_timeline_reason_label(event)} · "
            f"{event.get('scene_progression_tag')} ({event.get('scene_progression_tag_zh')}) · "
            f"{event.get('public_action_summary') or event.get('public_response_summary')} · "
            f"{event.get('summary_fingerprint')}"
        )
        for event in run_payload.get("timeline") or ()
    ) or "- No timeline events persisted."
    rule_cue_summary = run_payload.get("rule_cue_summary") or {}
    clue_progression = rule_cue_summary.get("clue_progression") or {}
    variant_behavior = run_payload.get("variant_behavior_summary") or {}
    battle_log = run_payload.get("battle_log_summary") or {}
    round_battle_logs = run_payload.get("round_battle_logs") or ()
    operator_highlights = run_payload.get("operator_replay_highlights") or ()
    handoff_notes_zh = run_payload.get("operator_handoff_notes_zh") or ()
    attention_items_zh = run_payload.get("operator_attention_items_zh") or ()
    action_semantics = run_payload.get("action_semantics_summary") or {}
    ledger = run_payload.get("investigation_continuity_ledger") or {}
    ledger_counts = run_payload.get("ledger_item_counts") or {}
    npc_claim_memory = run_payload.get("npc_claim_memory") or {}
    clue_graph = run_payload.get("clue_graph_consistency") or {}
    observer_narration = run_payload.get("observer_narration") or build_observer_narration(
        run_payload
    )
    telemetry = run_payload.get("cyber_cricket_telemetry") or build_cyber_cricket_telemetry(
        run_payload,
        replay_viewer_generated=True,
    )
    locale_metadata = _locale_metadata(run_payload)
    real_provider_success = run_payload.get("real_provider_success") is True
    battle_log_lines = "\n".join(
        (
            f"- Round {row.get('round_index')} · 本轮发生了什么: "
            f"{row.get('round_battle_log_summary_zh')} · "
            f"关键行动: {', '.join(str(item) for item in row.get('round_key_actions', ())) } · "
            f"线索 / 压力变化: {row.get('round_clue_or_pressure_shift')} · "
            f"下一轮钩子: {row.get('round_next_hook_zh')}"
        )
        for row in round_battle_logs
    ) or "- No public-safe battle-log summary was available."
    highlight_lines = "\n".join(
        (
            f"- {item.get('highlight_type')} / {item.get('highlight_type_zh')} · "
            f"Round {item.get('source_round')} · {item.get('summary_zh')} · "
            f"public_safe={str(bool(item.get('public_safe'))).lower()} · "
            f"not_authoritative={str(bool(item.get('not_authoritative'))).lower()}"
        )
        for item in operator_highlights
        if isinstance(item, Mapping)
    ) or "- No operator replay highlights were available."
    handoff_lines = "\n".join(
        f"- {note}" for note in handoff_notes_zh
    ) or "- No handoff notes were available."
    attention_lines = "\n".join(
        f"- {item}" for item in attention_items_zh
    ) or "- No operator attention items were available."
    ledger_lines = _ledger_markdown_lines(ledger)
    npc_claim_memory_lines = _npc_claim_memory_markdown_lines(npc_claim_memory)
    clue_graph_lines = _clue_graph_markdown_lines(clue_graph)
    return "\n".join(
        (
            "# 回放 / 观察者视图 · Generated Full-Auto Replay Viewer",
            "",
            "塞博斗蛐蛐预览。Cyber-cricket observer view.",
            "",
            "Sandbox only. Artifact-only. Not authoritative. No DB write. "
            + (
                "No real provider call during rendering. "
                if real_provider_success
                else "No real provider. "
            )
            + "No review enqueue. No canonical mutation. "
            "No table-loop. Requires human review for handoff.",
            "",
            "Technical flags: `mock_provider`, `not_authoritative`, "
            "`canonical_state_mutated=false`, `provider_preset`, `variant_fingerprint`.",
            f"`display_locale={locale_metadata['display_locale']}`. "
            f"`language_preference={locale_metadata['language_preference']}`. "
            f"`localized_copy_profile={locale_metadata['localized_copy_profile']}`.",
            "",
            "这是一个本地开发用预览，不会写入正式跑团状态。"
            "所有结果都是 artifact-only，需要人工审阅后才能用于正式交接。",
            "",
            *(_real_provider_success_markdown_lines(run_payload) if real_provider_success else ()),
            "## 自动生成调查员队伍 / AI KP + AI PL roster",
            roster,
            "",
            "## Operator replay highlights / 回放高亮",
            f"- operator_highlights_present: `{str(bool(run_payload.get('operator_highlights_present'))).lower()}`",
            f"- handoff_notes_present: `{str(bool(run_payload.get('handoff_notes_present'))).lower()}`",
            f"- operator_attention_item_count: `{run_payload.get('operator_attention_item_count', 0)}`",
            highlight_lines,
            "",
            "## Operator handoff notes / 交接注意点",
            handoff_lines,
            "",
            "## Operator attention items / operator 注意项",
            attention_lines,
            "",
            "## Observer narration / 观战叙事",
            f"- spectator_readability_label: `{observer_narration.get('spectator_readability_label', '')}`",
            f"- observer_narration_summary: {observer_narration.get('observer_narration_summary', '')}",
            f"- observer_narration_summary_zh: {observer_narration.get('observer_narration_summary_zh', '')}",
            f"- next_scene_hook: {observer_narration.get('next_scene_hook', '')}",
            f"- round_observer_beats: `{len(observer_narration.get('round_observer_beats') or ())}`",
            f"- highlighted_investigator_actions: `{len(observer_narration.get('highlighted_investigator_actions') or ())}`",
            f"- highlighted_npc_claim_moments: `{len(observer_narration.get('highlighted_npc_claim_moments') or ())}`",
            f"- highlighted_clue_graph_moments: `{len(observer_narration.get('highlighted_clue_graph_moments') or ())}`",
            "",
            "## 逐轮战报 / Battle-log summary",
            f"- battle_log_summary_present: `{str(bool(battle_log.get('battle_log_summary_present'))).lower()}`",
            f"- round_next_hook_present: `{str(bool(battle_log.get('round_next_hook_present'))).lower()}`",
            f"- 可读回放摘要: {battle_log.get('battle_log_profile_zh', '')}",
            f"- battle-log profile: {battle_log.get('battle_log_profile', '')}",
            battle_log_lines,
            "",
            "## Investigation continuity ledger / 调查连续性账本",
            f"- ledger_context_included: `{str(bool(run_payload.get('ledger_context_included'))).lower()}`",
            f"- ledger_public_safe: `{str(bool(run_payload.get('ledger_public_safe'))).lower()}`",
            f"- NPC 说法: `{ledger_counts.get('npc_claim', 0)}`",
            f"- 线索线: `{ledger_counts.get('clue_thread', 0)}`",
            f"- 未解问题: `{ledger_counts.get('open_question', 0)}`",
            f"- 可能矛盾: `{ledger_counts.get('possible_contradiction', 0)}`",
            f"- 下一调查优先级: `{ledger_counts.get('next_priority', 0)}`",
            ledger_lines,
            "",
            "## NPC claim memory / NPC 说法记忆",
            f"- npc_claim_memory_version: `{npc_claim_memory.get('npc_claim_memory_version', '')}`",
            f"- npc_claim_context_included: `{str(bool(run_payload.get('npc_claim_context_included'))).lower()}`",
            f"- npc_claim_memory_public_safe: `{str(bool(run_payload.get('npc_claim_memory_public_safe'))).lower()}`",
            f"- Named NPCs / 具名 NPC: `{run_payload.get('named_npc_count', 0)}`",
            f"- NPC claims / NPC 说法: `{run_payload.get('npc_claim_count_total', 0)}`",
            f"- NPC follow-up / NPC 追问: `{run_payload.get('npc_claim_followup_count', 0)}`",
            f"- Possible NPC contradictions / NPC 可能矛盾: `{run_payload.get('npc_claim_possible_contradiction_count', 0)}`",
            npc_claim_memory_lines,
            "",
            "## Clue graph consistency / 线索图一致性",
            f"- clue_graph_version: `{clue_graph.get('clue_graph_version', '')}`",
            f"- clue_graph_context_included: `{str(bool(run_payload.get('clue_graph_context_included'))).lower()}`",
            f"- clue_graph_public_safe: `{str(bool(run_payload.get('clue_graph_public_safe'))).lower()}`",
            f"- Clue nodes / 线索节点: `{run_payload.get('clue_node_count', 0)}`",
            f"- Clue dependencies / 线索依赖: `{run_payload.get('clue_edge_count', 0)}`",
            f"- Supports / challenges NPC claims / 支持 / 挑战 NPC 说法: `{run_payload.get('npc_claim_support_edge_count', 0)}` / `{run_payload.get('npc_claim_challenge_edge_count', 0)}`",
            f"- Unresolved clue links / 未解线索关联: `{run_payload.get('open_question_clue_link_count', 0)}`",
            f"- orphan_clue_count: `{run_payload.get('orphan_clue_count', 0)}`",
            clue_graph_lines,
            "",
            "## 逐轮时间线 / Round-by-round timeline",
            timeline,
            "",
            "## 观察者摘要 / Observer summary",
            f"- variant: `{run_payload.get('variant')}`",
            f"- seed: `{run_payload.get('seed')}`",
            f"- Stop reason: `{run_payload.get('stop_reason')}`",
            f"- real_provider_success: `{str(bool(run_payload.get('real_provider_success'))).lower()}`",
            f"- provider_preset: `{run_payload.get('provider_preset', '')}`",
            f"- provider_model: `{run_payload.get('provider_model', '')}`",
            f"- provider_base_url_host: `{run_payload.get('provider_base_url_host', '')}`",
            f"- Run fingerprint: `{run_payload.get('run_fingerprint')}`",
            f"- timeline count: `{run_payload.get('timeline_count')}`",
            f"- memory count: `{run_payload.get('memory_count')}`",
            f"- consequence count: `{run_payload.get('consequence_count')}`",
            "",
            "## Local scenario pack / 本地团本 JSON",
            f"- local_scenario_pack_used: `{str(bool(run_payload.get('local_scenario_pack_used'))).lower()}`",
            f"- scenario_pack_id: `{run_payload.get('scenario_pack_id', '')}`",
            f"- Scenario title: {run_payload.get('scenario_pack_title', '')}",
            f"- Scenario summary: {run_payload.get('scenario_pack_summary', '')}",
            f"- Locations: `{run_payload.get('scenario_pack_location_count', 0)}`",
            f"- Location labels: {run_payload.get('scenario_pack_location_labels', '')}",
            f"- Location labels zh-CN: {run_payload.get('scenario_pack_location_labels_zh', '')}",
            f"- NPCs: `{run_payload.get('scenario_pack_npc_count', 0)}`",
            f"- NPC labels: {run_payload.get('scenario_pack_npc_labels', '')}",
            f"- NPC labels zh-CN: {run_payload.get('scenario_pack_npc_labels_zh', '')}",
            f"- Clue seeds: `{run_payload.get('scenario_pack_clue_seed_count', 0)}`",
            f"- Clue seed labels: {run_payload.get('scenario_pack_clue_seed_labels', '')}",
            f"- Clue seed labels zh-CN: {run_payload.get('scenario_pack_clue_seed_labels_zh', '')}",
            f"- scenario_pack_public_safe: `{str(bool(run_payload.get('scenario_pack_public_safe'))).lower()}`",
            f"- scenario_pack_not_authoritative: `{str(bool(run_payload.get('scenario_pack_not_authoritative'))).lower()}`",
            "",
            "## Variant behavior summary",
            f"- Behavior label: {variant_behavior.get('behavior_label', '')}",
            f"- summary: {variant_behavior.get('summary', '')}",
            f"- KP pacing: {variant_behavior.get('kp_pacing_label', '')}",
            f"- Pressure type: {variant_behavior.get('pressure_type', '')}",
            f"- Scenario focus: `{', '.join(str(item) for item in variant_behavior.get('scenario_focus_labels', ()))}`",
            f"- Party archetypes: `{', '.join(str(item) for item in variant_behavior.get('party_archetype_labels', ()))}`",
            f"- Rule cue profile: `{', '.join(str(item) for item in variant_behavior.get('rule_cue_profile', ()))}`",
            f"- Clue progression labels: `{', '.join(str(item) for item in variant_behavior.get('clue_progression_labels', ()))}`",
            "",
            "## CoC 规则提示 / CoC rule cue summary",
            f"- cue count: `{rule_cue_summary.get('cue_count', 0)}`",
            f"- cue types: `{', '.join(str(item) for item in rule_cue_summary.get('cue_types', ()))}`",
            f"- cue stop reason: `{rule_cue_summary.get('stop_reason') or ''}`",
            "",
            "## 行动语义 / Action semantics",
            f"- has_action_semantics: `{str(bool(action_semantics.get('has_action_semantics'))).lower()}`",
            f"- AI PL action intents: `{_distribution_label(action_semantics.get('action_intent_distribution'))}`",
            f"- AI KP response types: `{_distribution_label(action_semantics.get('keeper_response_distribution'))}`",
            f"- Scene progression tags: `{_distribution_label(action_semantics.get('scene_progression_distribution'))}`",
            f"- Action choice reason / 行动选择原因: {_first_timeline_reason(run_payload.get('timeline') or ())}",
            f"- Action coherence / 行动连贯性: `{action_semantics.get('action_coherence_score', 0)}`",
            f"- player_action_diversity_count: `{action_semantics.get('player_action_diversity_count', 0)}`",
            f"- scene_progression_count: `{action_semantics.get('scene_progression_count', 0)}`",
            f"- action_repetition_count: `{action_semantics.get('action_repetition_count', 0)}`",
            f"- action_diversity_score: `{action_semantics.get('action_diversity_score', 0)}`",
            f"- action_coherence_score: `{action_semantics.get('action_coherence_score', 0)}`",
            f"- action coherence score: `{action_semantics.get('action_coherence_score', 0)}`",
            f"- variant_action_profile_match: `{str(bool(action_semantics.get('variant_action_profile_match'))).lower()}`",
            f"- previous_turn_link_present: `{str(bool(action_semantics.get('previous_turn_link_present'))).lower()}`",
            "",
            "## 塞博斗蛐蛐可看性指标 / Cyber-cricket telemetry",
            f"- viewer_readiness_score: `{telemetry.get('viewer_readiness_score', 0)}`",
            f"- run_quality_label: `{telemetry.get('run_quality_label', '')}`",
            f"- diagnostic label zh-CN: `{telemetry.get('run_quality_label_zh', '')}`",
            f"- 可看性说明 / viewer_readiness_explanation: {telemetry.get('viewer_readiness_explanation', '')}",
            f"- 质量标签原因 / quality_label_reason: {telemetry.get('quality_label_reason', '')}",
            f"- 建议关注点 / recommended_operator_attention: {telemetry.get('recommended_operator_attention', '')}",
            f"- 逐轮推进 / round count: `{telemetry.get('round_count', 0)}`",
            f"- actor turn count: `{telemetry.get('actor_turn_count', 0)}`",
            f"- KP turn count: `{telemetry.get('kp_turn_count', 0)}`",
            f"- player turn count: `{telemetry.get('player_turn_count', 0)}`",
            f"- player_action_diversity_count: `{telemetry.get('player_action_diversity_count', 0)}`",
            f"- scene_progression_count: `{telemetry.get('scene_progression_count', 0)}`",
            f"- action_repetition_count: `{telemetry.get('action_repetition_count', 0)}`",
            f"- action_diversity_score: `{telemetry.get('action_diversity_score', 0)}`",
            f"- action_coherence_score: `{telemetry.get('action_coherence_score', 0)}`",
            f"- variant_action_profile_match: `{str(bool(telemetry.get('variant_action_profile_match'))).lower()}`",
            f"- previous_turn_link_present: `{str(bool(telemetry.get('previous_turn_link_present'))).lower()}`",
            f"- battle_log_summary_present: `{str(bool(telemetry.get('battle_log_summary_present'))).lower()}`",
            f"- round_next_hook_present: `{str(bool(telemetry.get('round_next_hook_present'))).lower()}`",
            f"- operator_highlights_present: `{str(bool(telemetry.get('operator_highlights_present'))).lower()}`",
            f"- handoff_notes_present: `{str(bool(telemetry.get('handoff_notes_present'))).lower()}`",
            f"- operator_attention_item_count: `{telemetry.get('operator_attention_item_count', 0)}`",
            f"- has_action_semantics: `{str(bool(telemetry.get('has_action_semantics'))).lower()}`",
            f"- provider call count: `{telemetry.get('provider_call_count', 0)}`",
            f"- 规则提示 / rule cue count: `{telemetry.get('rule_cue_count', 0)}`",
            f"- 线索推进 / clue discovered count: `{telemetry.get('clue_discovered_count', 0)}`",
            f"- uncertain clue count: `{telemetry.get('uncertain_clue_count', 0)}`",
            f"- npc reaction shift count: `{telemetry.get('npc_reaction_shift_count', 0)}`",
            f"- 观察者可读性 / observer summary present: `{str(bool(telemetry.get('observer_summary_present'))).lower()}`",
            "",
            "## 线索推进 / Clue progression",
            f"- discovered clue refs: `{', '.join(str(item) for item in clue_progression.get('discovered_clue_refs', ()))}`",
            f"- uncertain clue refs: `{', '.join(str(item) for item in clue_progression.get('uncertain_clue_refs', ()))}`",
            f"- remaining core clue count: `{clue_progression.get('remaining_core_clue_count', '')}`",
            "",
            "## Source artifact excerpts",
            "",
            "### Preview Markdown",
            preview_markdown,
            "",
            "### Summary Markdown",
            summary_markdown,
            "",
        )
    )


def _missing_required_ack(args: argparse.Namespace) -> str | None:
    for attr, flag in REQUIRED_ACK_FLAGS.items():
        if not bool(getattr(args, attr)):
            return flag
    return None


def _validate_paths(paths: Mapping[str, Path]) -> tuple[str, str] | None:
    for field, path in paths.items():
        normalized = str(path).replace("\\", "/").casefold()
        if "data/coc_runner.db" in normalized:
            return ("Production DB path is forbidden.", field)
        if ".." in path.parts:
            return ("Path traversal is forbidden.", field)
        if field.startswith("output_"):
            continue
        if not path.exists() or not path.is_file():
            return ("Input artifact file is missing.", field)
    return None


def _scan_forbidden_text(*texts: str) -> str | None:
    normalized = _strip_allowed_boundary_text("\n".join(texts)).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return f"forbidden marker found: {marker}"
    for phrase in MISLEADING_PHRASES:
        if phrase.casefold() in normalized:
            return f"misleading phrase found: {phrase}"
    return None


def _strip_allowed_boundary_text(text: str) -> str:
    replacements = {
        "No table-loop": "table-loop-not-run",
        "table_loop_used": "table-loop-boundary-field",
        "table-loop used": "table-loop-boundary-copy",
        "No review enqueue": "review-not-enqueued",
        "review_enqueued": "review-boundary-field",
        "review enqueued": "review-boundary-copy",
        "No canonical mutation": "canonical-not-mutated",
        "canonical_state_mutated": "canonical-boundary-field",
        "canonical state mutated": "canonical-boundary-copy",
        "No DB write": "db-not-written",
        "db_written": "db-boundary-field",
        "DB written": "db-boundary-copy",
        "No real provider": "real-provider-not-used",
        "real_provider_touched": "real-provider-boundary-field",
        "real provider touched": "real-provider-boundary-copy",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "raw provider body persisted": "raw-provider-body-boundary-copy",
        "No behavior memory update": "behavior-memory-not-updated",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "behavior memory updated": "behavior-memory-boundary-copy",
        "Not authoritative": "not-authoritative-boundary",
        "not_authoritative": "not-authoritative-field",
        "Requires human review for handoff": "human-review-required-for-handoff",
        "requires_human_review_for_handoff": "human-review-boundary-field",
        "KP-only truth fingerprint only": "kp-truth-fingerprint-only",
        "player-private profiles": "player-private-profiles-boundary",
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
        normalized = normalized.replace(source.casefold(), replacement.casefold())
    return normalized


def _actor_card(actor: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<article class="actor-card">',
            f"<h3>{_e(actor.get('display_name'))}</h3>",
            f"<p>{_e(actor.get('role'))}</p>",
            f"<p>{_e(actor.get('archetype'))} {_e(actor.get('occupation'))}</p>",
            f"<code>{_e(actor.get('actor_id'))}</code>",
            "</article>",
        )
    )


def _timeline_row(event: Mapping[str, Any]) -> str:
    cue_types = ", ".join(str(item) for item in event.get("rule_cue_types", ()))
    semantic_label = _timeline_semantic_label(event)
    reason_label = _timeline_reason_label(event)
    readable_summary = event.get("turn_readable_summary")
    readable_summary_zh = event.get("turn_readable_summary_zh")
    return "\n".join(
        (
            "<li>",
            f"<strong>Round {_e(event.get('round_index'))}</strong>",
            f"<span>{_e(event.get('actor_id'))}</span>",
            f"<span>{_e(event.get('event_kind'))}</span>",
            f"<span>{_e(semantic_label)}</span>",
            f"<em>{_e(event.get('scene_progression_tag'))} / {_e(event.get('scene_progression_tag_zh'))}</em>",
            f"<p><strong>Action choice reason / 行动选择原因:</strong> {_e(reason_label)}</p>",
            f"<p><strong>可读回放摘要:</strong> {_e(readable_summary_zh or readable_summary)}</p>",
            f"<p>{_e(event.get('public_action_summary') or event.get('public_response_summary'))}</p>",
            f"<code>{_e(event.get('summary_fingerprint'))}</code>",
            f"<em>{_e(cue_types)}</em>",
            "</li>",
        )
    )


def _battle_log_card(row: Mapping[str, Any]) -> str:
    key_actions = ", ".join(str(item) for item in row.get("round_key_actions", ()))
    return "\n".join(
        (
            '<article class="card battle-log-card">',
            f"<h3>Round {_e(row.get('round_index'))} · 本轮发生了什么</h3>",
            f"<p>{_e(row.get('round_battle_log_summary_zh'))}</p>",
            f"<p>{_e(row.get('round_battle_log_summary'))}</p>",
            f"<p><strong>关键行动:</strong> {_e(key_actions)}</p>",
            f"<p><strong>线索 / 压力变化:</strong> {_e(row.get('round_clue_or_pressure_shift'))}</p>",
            f"<p><strong>下一轮钩子:</strong> {_e(row.get('round_next_hook_zh'))}</p>",
            f"<p><strong>Next hook:</strong> {_e(row.get('round_next_hook'))}</p>",
            "</article>",
        )
    )


def _operator_highlight_card(item: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<article class="card operator-highlight-card">',
            f"<h3>{_e(item.get('highlight_type_zh'))} / {_e(item.get('highlight_type'))}</h3>",
            f"<p>{_e(item.get('summary_zh'))}</p>",
            f"<p>{_e(item.get('summary'))}</p>",
            f"<p><strong>source round:</strong> {_e(item.get('source_round'))}</p>",
            f"<p><strong>related action:</strong> {_e(item.get('related_action_intent'))}</p>",
            f"<p><strong>related KP response:</strong> {_e(item.get('related_keeper_response_type'))}</p>",
            f"<p><strong>scene tag:</strong> {_e(item.get('related_scene_progression_tag'))}</p>",
            f"<p><code>public_safe={str(bool(item.get('public_safe'))).lower()}</code> "
            f"<code>not_authoritative={str(bool(item.get('not_authoritative'))).lower()}</code></p>",
            "</article>",
        )
    )


def _ledger_item_card(item: Mapping[str, Any], label: str) -> str:
    return "\n".join(
        (
            '<article class="card ledger-card">',
            f"<h3>{_e(label)} / {_e(item.get('item_type'))}</h3>",
            f"<p>{_e(item.get('summary_zh') or item.get('summary'))}</p>",
            f"<p>{_e(item.get('summary'))}</p>",
            f"<p><strong>source round:</strong> {_e(item.get('source_round'))}</p>",
            f"<p><strong>actor:</strong> {_e(item.get('source_actor_id'))}</p>",
            f"<p><strong>clue:</strong> {_e(item.get('related_clue'))}</p>",
            f"<p><strong>NPC:</strong> {_e(item.get('related_npc'))}</p>",
            f"<p><code>public_safe={str(bool(item.get('public_safe'))).lower()}</code> "
            f"<code>not_authoritative={str(bool(item.get('not_authoritative'))).lower()}</code></p>",
            "</article>",
        )
    )


def _npc_memory_card(item: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<article class="card npc-memory-card">',
            f"<h3>具名 NPC / {_e(item.get('npc_display_name'))}</h3>",
            f"<p><strong>npc_id:</strong> {_e(item.get('npc_id'))}</p>",
            f"<p><strong>role:</strong> {_e(item.get('npc_role'))}</p>",
            f"<p><strong>location:</strong> {_e(item.get('associated_location'))}</p>",
            f"<p>{_e(item.get('public_description'))}</p>",
            f"<p><strong>claims:</strong> {_e(item.get('claim_count'))} · "
            f"<strong>open questions:</strong> {_e(item.get('open_question_count'))} · "
            f"<strong>possible contradictions:</strong> {_e(item.get('possible_contradiction_count'))}</p>",
            f"<p><code>public_safe={str(bool(item.get('public_safe'))).lower()}</code> "
            f"<code>not_authoritative={str(bool(item.get('not_authoritative'))).lower()}</code></p>",
            "</article>",
        )
    )


def _npc_claim_card(item: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<article class="card npc-claim-card">',
            f"<h3>NPC 说法 / {_e(item.get('npc_display_name'))}</h3>",
            f"<p>{_e(item.get('claim_summary_zh') or item.get('claim_summary'))}</p>",
            f"<p>{_e(item.get('claim_summary'))}</p>",
            f"<p><strong>status:</strong> {_e(item.get('claim_status'))} / {_e(item.get('claim_status_zh'))}</p>",
            f"<p><strong>round:</strong> {_e(item.get('source_round'))} · "
            f"<strong>actor:</strong> {_e(item.get('source_actor_id'))}</p>",
            f"<p><strong>clue:</strong> {_e(item.get('related_clue'))}</p>",
            f"<p><strong>open question:</strong> {_e(item.get('related_open_question'))}</p>",
            f"<p><code>public_safe={str(bool(item.get('public_safe'))).lower()}</code> "
            f"<code>not_authoritative={str(bool(item.get('not_authoritative'))).lower()}</code></p>",
            "</article>",
        )
    )


def _npc_contradiction_card(item: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<article class="card npc-contradiction-card">',
            f"<h3>NPC 可能矛盾 / {_e(item.get('npc_display_name'))}</h3>",
            f"<p>{_e(item.get('contradiction_summary_zh') or item.get('contradiction_summary'))}</p>",
            f"<p>{_e(item.get('contradiction_summary'))}</p>",
            f"<p><strong>claim:</strong> {_e(item.get('claim_id'))}</p>",
            f"<p><strong>round:</strong> {_e(item.get('source_round'))}</p>",
            f"<p><strong>clue:</strong> {_e(item.get('related_clue'))}</p>",
            f"<p><code>public_safe={str(bool(item.get('public_safe'))).lower()}</code> "
            f"<code>not_authoritative={str(bool(item.get('not_authoritative'))).lower()}</code></p>",
            "</article>",
        )
    )


def _clue_node_card(item: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<article class="card clue-node-card">',
            f"<h3>线索节点 / {_e(item.get('clue_label'))}</h3>",
            f"<p>{_e(item.get('clue_label_zh'))}</p>",
            f"<p><strong>type:</strong> {_e(item.get('clue_type'))}</p>",
            f"<p><strong>round:</strong> {_e(item.get('source_round'))} · "
            f"<strong>actor:</strong> {_e(item.get('source_actor_id'))}</p>",
            f"<p><strong>location:</strong> {_e(item.get('related_location'))}</p>",
            f"<p><code>public_safe={str(bool(item.get('public_safe'))).lower()}</code> "
            f"<code>not_authoritative={str(bool(item.get('not_authoritative'))).lower()}</code></p>",
            "</article>",
        )
    )


def _clue_edge_card(item: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<article class="card clue-edge-card">',
            f"<h3>线索依赖 / {_e(item.get('relation_type'))}</h3>",
            f"<p>{_e(item.get('relation_summary_zh'))}</p>",
            f"<p>{_e(item.get('relation_summary'))}</p>",
            f"<p><strong>from:</strong> {_e(item.get('from_clue_id'))}</p>",
            f"<p><strong>to:</strong> {_e(item.get('to_target_type'))} · {_e(item.get('to_target_id'))}</p>",
            f"<p><code>public_safe={str(bool(item.get('public_safe'))).lower()}</code> "
            f"<code>not_authoritative={str(bool(item.get('not_authoritative'))).lower()}</code></p>",
            "</article>",
        )
    )


def _ledger_markdown_lines(ledger: Mapping[str, Any]) -> str:
    if not ledger:
        return "- No investigation continuity ledger was available."
    rows: list[str] = []
    sections = (
        ("npc_claims", "NPC 说法"),
        ("clue_threads", "线索线"),
        ("open_questions", "未解问题"),
        ("suspected_contradictions", "可能矛盾"),
        ("next_investigation_priorities", "下一调查优先级"),
    )
    for key, label in sections:
        for item in (ledger.get(key) or [])[:2]:
            if not isinstance(item, Mapping):
                continue
            rows.append(
                f"- {label}: {item.get('summary_zh') or item.get('summary')} "
                f"(round={item.get('source_round')}, "
                f"public_safe={str(bool(item.get('public_safe'))).lower()}, "
                f"not_authoritative={str(bool(item.get('not_authoritative'))).lower()})"
            )
    return "\n".join(rows) or "- Ledger exists, but no compact public-safe rows were available."


def _npc_claim_memory_markdown_lines(memory: Mapping[str, Any]) -> str:
    if not memory:
        return "- No NPC claim memory was available."
    rows: list[str] = []
    for npc in (memory.get("named_npcs") or [])[:3]:
        if not isinstance(npc, Mapping):
            continue
        rows.append(
            f"- Named NPCs / 具名 NPC: {npc.get('npc_display_name')} "
            f"(`{npc.get('npc_id')}`) · claims={npc.get('claim_count')} · "
            f"possible_contradictions={npc.get('possible_contradiction_count')} · "
            f"public_safe={str(bool(npc.get('public_safe'))).lower()} · "
            f"not_authoritative={str(bool(npc.get('not_authoritative'))).lower()}"
        )
    for claim in (memory.get("npc_claim_threads") or [])[:3]:
        if not isinstance(claim, Mapping):
            continue
        rows.append(
            f"- NPC claims / NPC 说法: {claim.get('npc_display_name')} · "
            f"{claim.get('claim_summary_zh') or claim.get('claim_summary')} · "
            f"status={claim.get('claim_status')} / {claim.get('claim_status_zh')} · "
            f"round={claim.get('source_round')}"
        )
    for contradiction in (memory.get("possible_npc_contradictions") or [])[:2]:
        if not isinstance(contradiction, Mapping):
            continue
        rows.append(
            f"- Possible NPC contradictions / NPC 可能矛盾: "
            f"{contradiction.get('npc_display_name')} · "
            f"{contradiction.get('contradiction_summary_zh') or contradiction.get('contradiction_summary')}"
        )
    return "\n".join(rows) or "- NPC claim memory exists, but no compact rows were available."


def _clue_graph_markdown_lines(graph: Mapping[str, Any]) -> str:
    if not graph:
        return "- No clue graph consistency data was available."
    rows: list[str] = []
    for node in (graph.get("clue_nodes") or [])[:3]:
        if not isinstance(node, Mapping):
            continue
        rows.append(
            f"- Clue nodes / 线索节点: {node.get('clue_label')} · "
            f"type={node.get('clue_type')} · round={node.get('source_round')} · "
            f"not_authoritative={str(bool(node.get('not_authoritative'))).lower()}"
        )
    for edge in (graph.get("clue_edges") or [])[:3]:
        if not isinstance(edge, Mapping):
            continue
        rows.append(
            f"- Clue dependencies / 线索依赖: {edge.get('relation_type')} · "
            f"{edge.get('relation_summary')}"
        )
    return "\n".join(rows) or "- Clue graph exists, but no compact rows were available."


def _timeline_semantic_label(event: Mapping[str, Any]) -> str:
    if event.get("action_intent"):
        return f"{event.get('action_intent')} ({event.get('action_intent_zh')})"
    if event.get("keeper_response_type"):
        return (
            f"{event.get('keeper_response_type')} "
            f"({event.get('keeper_response_type_zh')})"
        )
    return "unclassified"


def _timeline_reason_label(event: Mapping[str, Any]) -> str:
    if event.get("action_choice_reason") or event.get("action_choice_reason_zh"):
        return (
            f"{event.get('action_choice_reason', '')} / "
            f"{event.get('action_choice_reason_zh', '')}"
        )
    if event.get("keeper_response_reason") or event.get("keeper_response_reason_zh"):
        return (
            f"{event.get('keeper_response_reason', '')} / "
            f"{event.get('keeper_response_reason_zh', '')}"
        )
    return "public-safe deterministic fallback / 公开安全的确定性回退"


def _first_timeline_reason(timeline: Sequence[Any]) -> str:
    for event in timeline:
        if isinstance(event, Mapping):
            reason = _timeline_reason_label(event)
            if reason:
                return reason
    return "public-safe deterministic fallback / 公开安全的确定性回退"


def _provider_runtime_label(payload: Mapping[str, Any]) -> str:
    if payload.get("provider_preset") == "ollama-generate":
        return "Localhost Ollama"
    if payload.get("provider_preset") == "openai-compatible-chat":
        return "Localhost OpenAI-compatible"
    if payload.get("provider_preset") == "llama-cpp-completion":
        return "Localhost llama.cpp"
    return "Localhost provider"


def _real_provider_success_panel(payload: Mapping[str, Any]) -> tuple[str, ...]:
    return (
        '<section class="panel provider-success">',
        "<h2>Real provider success / 真实 provider 已跑通</h2>",
        '<div class="cards">',
        _card(
            _provider_runtime_label(payload),
            (
                f"provider_preset={payload.get('provider_preset')} · "
                f"provider_model={payload.get('provider_model')} · "
                f"provider_model_source={payload.get('provider_model_source')}"
            ),
        ),
        _card(
            "max_rounds_reached",
            (
                f"stop_reason={payload.get('stop_reason')} · "
                f"provider_base_url_host={payload.get('provider_base_url_host')} · "
                "raw_provider_body_persisted=false"
            ),
        ),
        _card(
            "Safety boundary",
            "No DB write. No review enqueue. No canonical mutation. No table-loop. No behavior memory update.",
        ),
        "</div>",
        '<dl class="summary-grid">',
        _row("real_provider_success", str(bool(payload.get("real_provider_success"))).lower()),
        _row("real_provider_smoke_status", payload.get("real_provider_smoke_status")),
        _row("provider_called", str(bool(payload.get("provider_called"))).lower()),
        _row("scenario_generated", str(bool(payload.get("scenario_generated"))).lower()),
        _row("party_generated", str(bool(payload.get("party_generated"))).lower()),
        _row("loop_ran", str(bool(payload.get("loop_ran"))).lower()),
        _row("max_rounds_reached", str(bool(payload.get("max_rounds_reached"))).lower()),
        "</dl>",
        "</section>",
    )


def _real_provider_success_markdown_lines(payload: Mapping[str, Any]) -> tuple[str, ...]:
    return (
        "## Real provider success / 真实 provider 已跑通",
        f"- runtime: `{_provider_runtime_label(payload)}`",
        f"- provider_preset: `{payload.get('provider_preset', '')}`",
        f"- provider_model: `{payload.get('provider_model', '')}`",
        f"- provider_model_source: `{payload.get('provider_model_source', '')}`",
        f"- provider_base_url_host: `{payload.get('provider_base_url_host', '')}`",
        f"- stop_reason: `{payload.get('stop_reason', '')}`",
        "- raw_provider_body_persisted=false",
        "- No DB write",
        "- No review enqueue",
        "- No canonical mutation",
        "- No table-loop",
        "- No behavior memory update",
        "",
    )


def _distribution_label(value: Any) -> str:
    if not isinstance(value, Mapping):
        return ""
    return ", ".join(f"{key}={count}" for key, count in sorted(value.items()))


def _locale_metadata(payload: Mapping[str, Any]) -> Mapping[str, str]:
    defaults = display_locale_payload()
    return {
        "display_locale": str(payload.get("display_locale") or defaults["display_locale"]),
        "language_preference": str(
            payload.get("language_preference") or defaults["language_preference"]
        ),
        "localized_copy_profile": str(
            payload.get("localized_copy_profile") or defaults["localized_copy_profile"]
        ),
    }


def _card(title: str, body: str) -> str:
    return f"<article><h3>{_e(title)}</h3><p>{_e(body)}</p></article>"


def _badge(text: str) -> str:
    return f'<span class="badge">{_e(text)}</span>'


def _row(label: str, value: Any) -> str:
    return f"<dt>{_e(label)}</dt><dd>{_e(value)}</dd>"


def _e(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _write_error(stream: TextIO, code: str, message: str, field: str | None = None) -> None:
    _write_json(
        stream,
        {"ok": False, "error": {"code": code, "message": message, "field": field}},
    )


def _css() -> str:
    return """
:root {
  color: #1f1a16;
  background: #f4ead6;
  font-family: Georgia, Cambria, serif;
}
body {
  margin: 0;
  background:
    radial-gradient(circle at 12% 14%, rgba(139, 61, 48, 0.26), transparent 25rem),
    radial-gradient(circle at 82% 8%, rgba(34, 101, 96, 0.24), transparent 26rem),
    linear-gradient(135deg, #fff8e8 0%, #dec99f 56%, #8f6646 100%);
}
.viewer {
  max-width: 1180px;
  margin: 0 auto;
  padding: 44px 24px 76px;
}
.hero, .panel {
  background: rgba(255, 251, 240, 0.92);
  border: 1px solid rgba(57, 38, 25, 0.17);
  border-radius: 28px;
  box-shadow: 0 22px 58px rgba(53, 38, 26, 0.16);
}
.hero {
  padding: 40px;
  margin-bottom: 22px;
}
.eyebrow {
  color: #7b3f31;
  font-size: 0.78rem;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}
h1 {
  font-size: clamp(2.4rem, 6vw, 5.8rem);
  line-height: 0.92;
  margin: 0 0 12px;
}
h2, h3 {
  margin: 0 0 12px;
}
.panel {
  padding: 24px;
  margin: 18px 0;
}
.badge-row, .cards, .roster {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.badge {
  border: 1px solid rgba(101, 61, 39, 0.3);
  border-radius: 999px;
  padding: 8px 12px;
  background: rgba(255, 242, 218, 0.8);
  color: #643928;
  font-weight: 700;
}
.cards article, .actor-card {
  flex: 1 1 190px;
  border: 1px solid rgba(57, 38, 25, 0.14);
  border-radius: 20px;
  padding: 16px;
  background: rgba(255, 247, 232, 0.94);
}
.timeline {
  display: grid;
  gap: 10px;
  padding-left: 20px;
}
.timeline li {
  padding: 12px;
  border-radius: 16px;
  background: rgba(242, 225, 197, 0.72);
}
.timeline span, .timeline code, .timeline em {
  margin-left: 12px;
}
.summary-grid {
  display: grid;
  grid-template-columns: minmax(210px, 320px) 1fr;
  gap: 8px 18px;
}
dt {
  color: #70442e;
  font-weight: 700;
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  background: rgba(38, 30, 24, 0.08);
  border-radius: 18px;
  padding: 16px;
}
""".strip()


if __name__ == "__main__":
    raise SystemExit(main())
