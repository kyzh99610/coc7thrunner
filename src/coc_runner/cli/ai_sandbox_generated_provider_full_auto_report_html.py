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
    "generated_scenario_ack": "--generated-scenario-ack",
    "generated_party_ack": "--generated-party-ack",
    "mock_provider_ack": "--mock-provider-ack",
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
            "Developer-only HTML report renderer for generated-provider full-auto "
            "AI Sandbox preview artifacts. It reads explicit JSON/Markdown files "
            "only; it does not call providers, write DB state, enqueue review, or "
            "mutate canonical state."
        )
    )
    parser.add_argument("--run-json", required=True)
    parser.add_argument("--preview-md", required=True)
    parser.add_argument("--summary-md", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--generated-scenario-ack", action="store_true")
    parser.add_argument("--generated-party-ack", action="store_true")
    parser.add_argument("--mock-provider-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-real-provider", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run_ai_sandbox_generated_provider_full_auto_report_html(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    missing_ack = _missing_required_ack(args)
    if missing_ack:
        _write_error(
            errors,
            "generated_provider_full_auto_report_missing_ack",
            f"Missing required boundary acknowledgement: {missing_ack}",
            missing_ack,
        )
        return 2

    paths = {
        "run_json": Path(args.run_json),
        "preview_md": Path(args.preview_md),
        "summary_md": Path(args.summary_md),
        "output": Path(args.output),
    }
    invalid_path = _validate_paths(paths)
    if invalid_path is not None:
        _write_error(
            errors,
            "generated_provider_full_auto_report_invalid_path",
            invalid_path[0],
            invalid_path[1],
        )
        return 2

    try:
        run_payload = json.loads(paths["run_json"].read_text(encoding="utf-8"))
        preview_md = paths["preview_md"].read_text(encoding="utf-8")
        summary_md = paths["summary_md"].read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError) as exc:
        _write_error(
            errors,
            "generated_provider_full_auto_report_input_read_failed",
            str(exc),
            "input",
        )
        return 2

    unsafe_input = _scan_forbidden_text(
        json.dumps(run_payload, ensure_ascii=False, sort_keys=True),
        preview_md,
        summary_md,
    )
    if unsafe_input is not None:
        _write_error(
            errors,
            "generated_provider_full_auto_report_input_unsafe",
            unsafe_input,
            "input",
        )
        return 2

    html_text = render_generated_provider_full_auto_report_html(
        run_payload=run_payload,
        preview_markdown=preview_md,
        summary_markdown=summary_md,
    )
    unsafe_html = _scan_forbidden_text(html_text)
    if unsafe_html is not None:
        _write_error(
            errors,
            "generated_provider_full_auto_report_html_unsafe",
            unsafe_html,
            "html",
        )
        return 2

    paths["output"].parent.mkdir(parents=True, exist_ok=True)
    paths["output"].write_text(html_text, encoding="utf-8")
    _write_json(
        output,
        {
            "ok": True,
            "output_path": str(paths["output"]),
            "display_locale": _locale_metadata(run_payload)["display_locale"],
            "language_preference": _locale_metadata(run_payload)["language_preference"],
            "localized_copy_profile": _locale_metadata(run_payload)[
                "localized_copy_profile"
            ],
            "generation_id": run_payload.get("generation_id"),
            "run_id": run_payload.get("run_id"),
            "stop_reason": run_payload.get("stop_reason"),
            "generation_provider_call_count": run_payload.get(
                "generation_provider_call_count"
            ),
            "run_provider_call_count": run_payload.get("run_provider_call_count"),
            "total_provider_call_count": run_payload.get("total_provider_call_count"),
            "run_fingerprint": run_payload.get("run_fingerprint"),
            "generation_fingerprint": run_payload.get("generation_fingerprint"),
            "integrated_fingerprint": run_payload.get("integrated_fingerprint"),
            "mock_provider": run_payload.get("mock_provider") is True,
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
    return run_ai_sandbox_generated_provider_full_auto_report_html(argv)


def render_generated_provider_full_auto_report_html(
    *,
    run_payload: Mapping[str, Any],
    preview_markdown: str,
    summary_markdown: str,
) -> str:
    roster = run_payload.get("party_roster") or ()
    timeline = run_payload.get("timeline") or ()
    actor_order = run_payload.get("actor_order") or ()
    scenario_quality = run_payload.get("scenario_quality_summary") or {}
    party_quality = run_payload.get("party_quality_summary") or {}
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
    ledger_updates = run_payload.get("ledger_updates_by_round") or ()
    npc_claim_memory = run_payload.get("npc_claim_memory") or {}
    clue_graph = run_payload.get("clue_graph_consistency") or {}
    observer_narration = run_payload.get(
        "observer_narration"
    ) or build_observer_narration(run_payload)
    telemetry = run_payload.get("cyber_cricket_telemetry") or build_cyber_cricket_telemetry(
        run_payload
    )
    investigator_quality = party_quality.get("investigator_public_summaries") or ()
    locale_metadata = _locale_metadata(run_payload)
    real_provider_success = run_payload.get("real_provider_success") is True
    guarantees = {
        "not_authoritative": run_payload.get("not_authoritative") is True,
        "canonical_state_mutated": run_payload.get("canonical_state_mutated") is False,
        "db_written": run_payload.get("db_written") is False,
        "review_enqueued": run_payload.get("review_enqueued") is False,
        "table_loop_used": run_payload.get("table_loop_used") is False,
        "behavior_memory_updated": run_payload.get("behavior_memory_updated") is False,
        "mock_provider": run_payload.get("mock_provider") is True,
        "real_provider_mode": run_payload.get("real_provider_mode") is True,
        "actual_http_transport": run_payload.get("actual_http_transport") is True,
        "test_http_server": run_payload.get("test_http_server") is True,
        "real_network_call": run_payload.get("real_network_call") is False,
        "fake_server_evidence_not_real_success": (
            run_payload.get("fake_server_evidence_not_real_success") is True
        ),
        "real_provider_touched": run_payload.get("real_provider_touched") is True,
        "raw_provider_body_persisted": (
            run_payload.get("raw_provider_body_persisted") is False
        ),
    }
    provider_badges = (
        (
            _badge("Real provider success"),
            _badge("真实 provider 已跑通"),
            _badge(_provider_runtime_label(run_payload)),
            _badge(str(run_payload.get("provider_model") or "provider_model unavailable")),
            _badge(str(run_payload.get("stop_reason") or "")),
            _badge("raw_provider_body_persisted=false"),
        )
        if real_provider_success
        else (
        (
            _badge("real-provider mode"),
            _badge("actual HTTP transport"),
            _badge("test HTTP server"),
            _badge("fake-server evidence, not real provider success"),
            _badge("real_network_call=false"),
            _badge("raw_provider_body_persisted=false"),
        )
        if run_payload.get("real_provider_mode") is True
        else (_badge("Mock provider only"),)
        )
    )
    provider_cards = (
        (
            _card(
                "Real provider success",
                "真实 provider 已跑通；localhost-only smoke reached max_rounds_reached.",
            ),
            _card(
                _provider_runtime_label(run_payload),
                (
                    f"provider_preset={run_payload.get('provider_preset')} · "
                    f"provider_model={run_payload.get('provider_model')} · "
                    f"provider_base_url_host={run_payload.get('provider_base_url_host')}"
                ),
            ),
        )
        if real_provider_success
        else (
        (
            _card(
                "real-provider mode",
                "Actual HTTP transport against test HTTP server only.",
            ),
            _card(
                "fake-server evidence, not real provider success",
                "real_network_call=false and raw_provider_body_persisted=false.",
            ),
        )
        if run_payload.get("real_provider_mode") is True
        else (_card("Mock provider only", "No localhost provider or model process touched."),)
        )
    )
    parts = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>AI 沙盒 · Generated provider-backed full-auto AI Sandbox</title>",
        "<style>",
        _css(),
        "</style>",
        "</head>",
        "<body>",
        '<main class="report">',
        '<section class="hero">',
        '<p class="eyebrow">塞博斗蛐蛐预览 · Cyber-cricket preview · Generated scenario · Generated party</p>',
        "<h1>AI 沙盒 · Generated provider-backed full-auto AI Sandbox</h1>",
        "<p class=\"hero-copy\">"
        f"{_e(_provider_hero_copy(run_payload))}</p>",
        "<p class=\"hero-copy\">这是一个本地开发用预览，不会写入正式跑团状态。"
        "所有结果都是 artifact-only，需要人工审阅后才能用于正式交接。</p>",
        '<div class="badge-row">',
        _badge("自动生成剧本"),
        _badge("自动生成调查员队伍"),
        _badge("AI KP + AI PL"),
        _badge("逐轮时间线"),
        _badge("观察者摘要"),
        _badge("CoC 规则提示"),
        _badge("线索推进"),
        _badge("沙盒限定"),
        _badge("仅 artifact 输出"),
        _badge("非权威状态"),
        _badge("不写 DB"),
        _badge("不调用真实 provider" if not real_provider_success else "仅调用 operator 授权的 localhost provider"),
        _badge("不入队 review"),
        _badge("不修改 canonical state"),
        _badge("不调用 table-loop"),
        _badge("交接前需要人工审阅"),
        _badge("Generated scenario"),
        _badge("Generated party"),
        _badge("Sandbox only"),
        *provider_badges,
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
        '<section class="panel cards-panel">',
        "<h2>safety boundary cards</h2>",
        '<div class="cards">',
        _card("Sandbox only", "Artifact-only generated preview; no production route."),
        _card("Generated scenario", "Public premise and fingerprints only."),
        _card("Generated party", "Public roster only; no raw player-private profiles."),
        *provider_cards,
        _card("No DB write", "No persistence or canonical state changes."),
        _card(
            "No real provider call during rendering" if real_provider_success else "No real provider",
            (
                "Report rendering reads explicit artifacts only."
                if real_provider_success
                else "No real provider calls happened."
            ),
        ),
        _card("No review enqueue", "Review handoff remains human-gated evidence."),
        _card("No canonical mutation", "Synthetic state is not authoritative."),
        _card("No table-loop", "No autonomous production table loop."),
        _card("No behavior memory update", "No future behavior conditioning changed."),
        _card("Requires human review for handoff", "No auto-approve path exists."),
        "</div>",
        "</section>",
        *(_real_provider_success_panel(run_payload) if real_provider_success else ()),
        '<section class="panel">',
        "<h2>自动生成剧本 / generated scenario premise</h2>",
        f"<p>{_e(run_payload.get('generated_scenario_public_premise'))}</p>",
        '<dl class="summary-grid">',
        _row("variant", run_payload.get("variant")),
        _row("seed", run_payload.get("seed")),
        _row("display_locale", locale_metadata["display_locale"]),
        _row("language_preference", locale_metadata["language_preference"]),
        _row("localized_copy_profile", locale_metadata["localized_copy_profile"]),
        _row("variant fingerprint", run_payload.get("variant_fingerprint")),
        _row("scenario artifact fingerprint", run_payload.get("scenario_artifact_fingerprint")),
        _row("party artifact fingerprint", run_payload.get("party_artifact_fingerprint")),
        _row("KP-only truth fingerprint only", run_payload.get("kp_only_truth_fingerprint")),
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
        '<section class="panel">',
        "<h2>自动生成剧本质量 / scenario quality summary</h2>",
        '<dl class="summary-grid">',
        _row("opening scene", scenario_quality.get("opening_scene_summary")),
        _row("location count", scenario_quality.get("location_count")),
        _row("NPC count", scenario_quality.get("npc_count")),
        _row("clue count", scenario_quality.get("clue_count")),
        _row("core clue count", scenario_quality.get("core_clue_count")),
        _row("red herring count", scenario_quality.get("red_herring_count")),
        _row("clue graph path", scenario_quality.get("clue_graph_path")),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>自动生成调查员队伍 / AI KP + AI PL roster</h2>",
        '<div class="roster">',
        *(_actor_card(actor) for actor in roster),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>CoC 规则提示 / CoC rule cue summary</h2>",
        '<div class="cards">',
        _card("Dice/SAN/combat cue cards", "Artifact-only cues; no dice result or canonical rule mutation."),
        _card("Non-authoritative warning", "Rule cues require keeper review before handoff."),
        "</div>",
        '<dl class="summary-grid">',
        _row("rule cue count", rule_cue_summary.get("cue_count")),
        _row("rule cue types", ", ".join(str(item) for item in rule_cue_summary.get("cue_types", ()))),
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
        _row("public facts / 公开事实", ledger_counts.get("public_fact")),
        _row("NPC 说法", ledger_counts.get("npc_claim")),
        _row("线索线", ledger_counts.get("clue_thread")),
        _row("未解问题", ledger_counts.get("open_question")),
        _row("可能矛盾", ledger_counts.get("possible_contradiction")),
        _row("地点线", ledger_counts.get("location_thread")),
        _row("压力线", ledger_counts.get("pressure_thread")),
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
        "<h2>party quality summary</h2>",
        '<dl class="summary-grid">',
        _row("KP style", party_quality.get("kp_style")),
        _row("KP pacing", party_quality.get("kp_pacing")),
        _row("KP safety boundary", party_quality.get("kp_safety_boundary")),
        "</dl>",
        '<div class="roster">',
        *(_investigator_quality_card(actor) for actor in investigator_quality),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>逐轮时间线 / round-by-round timeline</h2>",
        '<ol class="timeline">',
        *(_timeline_row(event) for event in timeline),
        "</ol>",
        "</section>",
        '<section class="panel">',
        "<h2>观察者摘要 / observer summary</h2>",
        '<dl class="summary-grid">',
        _row("stop reason", run_payload.get("stop_reason")),
        _row("generation provider call count", run_payload.get("generation_provider_call_count")),
        _row("run provider call count", run_payload.get("run_provider_call_count")),
        _row("total provider call count", run_payload.get("total_provider_call_count")),
        _row("retry count", run_payload.get("retry_count")),
        _row("timeline count", run_payload.get("timeline_count")),
        _row("memory count", run_payload.get("memory_count")),
        _row("consequence count", run_payload.get("consequence_count")),
        _row("actor order", ", ".join(str(item) for item in actor_order)),
        _row("run fingerprint", run_payload.get("run_fingerprint")),
        _row("generation fingerprint", run_payload.get("generation_fingerprint")),
        _row("integrated fingerprint", run_payload.get("integrated_fingerprint")),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>non-authoritative guarantees</h2>",
        '<dl class="summary-grid">',
        *(_row(label, str(value).lower()) for label, value in guarantees.items()),
        "</dl>",
        "</section>",
        '<section class="panel evidence">',
        "<h2>source Markdown evidence</h2>",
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


def _investigator_quality_card(actor: Mapping[str, Any]) -> str:
    skills = ", ".join(str(skill) for skill in actor.get("investigation_skills", ()))
    return "\n".join(
        (
            '<article class="actor-card quality-card">',
            f"<h3>{_e(actor.get('display_name'))}</h3>",
            f"<p>{_e(actor.get('archetype'))} · {_e(actor.get('occupation'))}</p>",
            f"<p>motivation: {_e(actor.get('motivation'))}</p>",
            f"<p>flaw/fear: {_e(actor.get('flaw_or_fear'))}</p>",
            f"<p>scenario hook: {_e(actor.get('personal_hook'))}</p>",
            f"<p>investigation skills: {_e(skills)}</p>",
            "</article>",
        )
    )


def _timeline_row(event: Mapping[str, Any]) -> str:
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


def _provider_hero_copy(payload: Mapping[str, Any]) -> str:
    if payload.get("real_provider_success") is True:
        return (
            "Real provider success / 真实 provider 已跑通. "
            f"{_provider_runtime_label(payload)} reached {payload.get('stop_reason')} "
            f"with provider_model={payload.get('provider_model')} and "
            "raw_provider_body_persisted=false."
        )
    if payload.get("real_provider_mode") is True:
        return (
            "A real-provider-shaped fake-server report for generated scenario, "
            "generated AI KP and AI PL party, and full-auto sandbox progression."
        )
    return (
        "A mock-provider report for generated scenario, generated AI KP and AI PL "
        "party, and full-auto sandbox progression."
    )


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
                f"provider_called={str(bool(payload.get('provider_called'))).lower()}"
            ),
        ),
        _card(
            "raw_provider_body_persisted=false",
            "No raw provider request or response body is persisted in public artifacts.",
        ),
        _card(
            "Safety boundary",
            "No DB write. No review enqueue. No canonical mutation. No table-loop. No behavior memory update.",
        ),
        "</div>",
        '<dl class="summary-grid">',
        _row("real_provider_success", str(bool(payload.get("real_provider_success"))).lower()),
        _row("real_provider_smoke_status", payload.get("real_provider_smoke_status")),
        _row("provider_preset", payload.get("provider_preset")),
        _row("provider_model", payload.get("provider_model")),
        _row("provider_model_source", payload.get("provider_model_source")),
        _row("provider_base_url_host", payload.get("provider_base_url_host")),
        _row("scenario_generated", str(bool(payload.get("scenario_generated"))).lower()),
        _row("party_generated", str(bool(payload.get("party_generated"))).lower()),
        _row("loop_ran", str(bool(payload.get("loop_ran"))).lower()),
        _row("max_rounds_reached", str(bool(payload.get("max_rounds_reached"))).lower()),
        _row("raw_provider_body_persisted", "false"),
        _row("db_written", "false"),
        _row("review_enqueued", "false"),
        _row("canonical_state_mutated", "false"),
        _row("table_loop_used", "false"),
        _row("behavior_memory_updated", "false"),
        "</dl>",
        "</section>",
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
        if field != "output" and (not path.exists() or not path.is_file()):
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
        "No review enqueue": "review-not-enqueued",
        "review_enqueued": "review-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "canonical_state_mutated": "canonical-boundary-field",
        "No DB write": "db-not-written",
        "db_written": "db-boundary-field",
        "No real provider": "real-provider-not-used",
        "real_provider_touched": "real-provider-boundary-field",
        "real_provider_mode": "real-provider-mode-boundary-field",
        "actual_http_transport": "actual-http-transport-boundary-field",
        "actual HTTP transport": "actual-http-transport-boundary-copy",
        "test_http_server": "test-http-server-boundary-field",
        "test HTTP server": "test-http-server-boundary-copy",
        "fake_server_evidence_not_real_success": "fake-server-evidence-boundary-field",
        "fake-server evidence, not real provider success": "fake-server-evidence-not-success",
        "real_network_call": "network-call-boundary-field",
        "real_network_call=false": "network-call-false-boundary-copy",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "raw_provider_body_persisted=false": "raw-provider-body-false-boundary-copy",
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
    _write_json(stream, {"ok": False, "error": {"code": code, "message": message, "field": field}})


def _css() -> str:
    return """
:root {
  color: #201a17;
  background: #f5ead4;
  font-family: Georgia, Cambria, serif;
}
body {
  margin: 0;
  background:
    radial-gradient(circle at 10% 12%, rgba(177, 86, 49, 0.25), transparent 28rem),
    radial-gradient(circle at 88% 10%, rgba(39, 103, 94, 0.24), transparent 26rem),
    linear-gradient(135deg, #fff6de 0%, #e7d0a5 55%, #b78355 100%);
}
.report {
  max-width: 1240px;
  margin: 0 auto;
  padding: 44px 24px 78px;
}
.hero, .panel {
  background: rgba(255, 250, 238, 0.91);
  border: 1px solid rgba(55, 37, 24, 0.17);
  border-radius: 30px;
  box-shadow: 0 22px 60px rgba(56, 39, 27, 0.15);
}
.hero {
  padding: 40px;
  margin-bottom: 22px;
}
.eyebrow {
  text-transform: uppercase;
  letter-spacing: 0.16em;
  color: #7a452e;
  font-size: 0.78rem;
}
h1, h2, h3 {
  margin: 0 0 12px;
  color: #241c17;
}
h1 {
  font-size: clamp(2.65rem, 6.7vw, 6.5rem);
  line-height: 0.9;
}
.hero-copy {
  max-width: 780px;
  font-size: 1.1rem;
}
.badge-row, .cards, .roster {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.badge {
  display: inline-flex;
  border: 1px solid rgba(105, 62, 40, 0.28);
  border-radius: 999px;
  padding: 8px 12px;
  background: rgba(255, 242, 217, 0.76);
  color: #643b28;
  font-weight: 700;
}
.panel {
  padding: 24px;
  margin: 18px 0;
}
.cards article, .actor-card {
  flex: 1 1 190px;
  border: 1px solid rgba(58, 38, 23, 0.15);
  border-radius: 20px;
  padding: 16px;
  background: rgba(255, 247, 232, 0.92);
}
.timeline {
  display: grid;
  gap: 10px;
  padding-left: 20px;
}
.timeline li {
  padding: 12px;
  border-radius: 16px;
  background: rgba(245, 229, 202, 0.7);
}
.timeline span, .timeline code {
  margin-left: 12px;
}
.summary-grid {
  display: grid;
  grid-template-columns: minmax(210px, 320px) 1fr;
  gap: 8px 18px;
}
dt {
  font-weight: 700;
  color: #6a4029;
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
