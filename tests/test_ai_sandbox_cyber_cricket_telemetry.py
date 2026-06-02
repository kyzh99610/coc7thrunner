from __future__ import annotations

import pytest

from coc_runner.application.ai_sandbox_cyber_cricket_telemetry import (
    RUN_QUALITY_LABELS,
    build_cyber_cricket_telemetry,
)


def test_telemetry_builder_creates_public_safe_summary_from_generated_run() -> None:
    telemetry = build_cyber_cricket_telemetry(_run_payload())

    assert telemetry["round_count"] == 2
    assert telemetry["actor_turn_count"] == 4
    assert telemetry["kp_turn_count"] == 2
    assert telemetry["player_turn_count"] == 2
    assert telemetry["provider_call_count"] == 6
    assert telemetry["rule_cue_count"] == 3
    assert telemetry["clue_discovered_count"] == 1
    assert telemetry["uncertain_clue_count"] == 1
    assert telemetry["npc_reaction_shift_count"] == 1
    assert telemetry["has_action_semantics"] is True
    assert telemetry["player_action_diversity_count"] == 2
    assert telemetry["scene_progression_count"] == 4
    assert telemetry["action_repetition_count"] == 0
    assert telemetry["action_diversity_score"] == 100
    assert telemetry["action_coherence_score"] == 88
    assert telemetry["variant_action_profile_match"] is True
    assert telemetry["previous_turn_link_present"] is True
    assert telemetry["battle_log_summary_present"] is True
    assert telemetry["round_next_hook_present"] is True
    assert telemetry["operator_highlights_present"] is True
    assert telemetry["handoff_notes_present"] is True
    assert telemetry["operator_attention_item_count"] == 3
    assert telemetry["stop_reason"] == "max_rounds_reached"
    assert telemetry["clue_progression_present"] is True
    assert telemetry["observer_summary_present"] is True
    assert telemetry["viewer_readiness_score"] == 100
    assert telemetry["run_quality_label"] == "demo-ready"
    assert telemetry["run_quality_label_zh"] == "可展示 Demo"
    assert "Replayable timeline" in telemetry["viewer_readiness_explanation"]
    assert "clue progression" in telemetry["viewer_readiness_explanation"]
    assert "observer summary" in telemetry["viewer_readiness_explanation"]
    assert "rule cue summary" in telemetry["viewer_readiness_explanation"]
    assert telemetry["quality_label_reason"]
    assert telemetry["recommended_operator_attention"]
    assert telemetry["not_authoritative"] is True
    assert telemetry["canonical_state_mutated"] is False
    assert telemetry["db_written"] is False
    assert telemetry["review_enqueued"] is False
    assert telemetry["table_loop_used"] is False
    assert telemetry["behavior_memory_updated"] is False


def test_viewer_readiness_score_is_deterministic() -> None:
    first = build_cyber_cricket_telemetry(_run_payload())
    second = build_cyber_cricket_telemetry(_run_payload())

    assert first["viewer_readiness_score"] == second["viewer_readiness_score"]
    assert first["run_quality_label"] == second["run_quality_label"]


def test_run_quality_label_is_allowlisted() -> None:
    telemetry = build_cyber_cricket_telemetry(_run_payload())

    assert telemetry["run_quality_label"] in RUN_QUALITY_LABELS


@pytest.mark.parametrize(
    ("stop_reason", "field"),
    (
        ("dice_required", "stopped_for_dice"),
        ("combat_or_san_required", "stopped_for_san_or_combat"),
        ("manual_review_required", "stopped_for_rule_adjudication"),
    ),
)
def test_stop_reason_flags(stop_reason: str, field: str) -> None:
    payload = {**_run_payload(), "stop_reason": stop_reason}
    telemetry = build_cyber_cricket_telemetry(payload)

    assert telemetry[field] is True
    assert telemetry["run_quality_label"] == "stopped-for-adjudication"


def test_needs_more_clues_when_no_clue_progression() -> None:
    payload = _run_payload()
    payload["rule_cue_summary"] = {
        "cue_count": 0,
        "cue_types": [],
        "clue_progression": {
            "discovered_clue_refs": [],
            "uncertain_clue_refs": [],
        },
    }

    telemetry = build_cyber_cricket_telemetry(payload)

    assert telemetry["run_quality_label"] == "needs-more-clues"
    assert "weak or missing" in telemetry["viewer_readiness_explanation"]
    assert "Weak/missing clue progression" in telemetry["quality_label_reason"]


def test_needs_more_player_action_explanation_mentions_player_action() -> None:
    payload = _run_payload()
    payload["timeline"] = [
        {
            "round_index": 1,
            "actor_id": "keeper",
            "event_kind": "kp_narration",
            "rule_cue_types": ["clue_discovered"],
        }
    ]

    telemetry = build_cyber_cricket_telemetry(payload)

    assert telemetry["run_quality_label"] == "needs-more-player-action"
    assert "Player action" in telemetry["viewer_readiness_explanation"]
    assert "Too few player-facing actions" in telemetry["quality_label_reason"]


def test_telemetry_does_not_include_raw_or_private_markers() -> None:
    telemetry_text = str(build_cyber_cricket_telemetry(_run_payload()))

    for marker in (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ):
        assert marker not in telemetry_text


def _run_payload() -> dict[str, object]:
    return {
        "stop_reason": "max_rounds_reached",
        "total_provider_call_count": 6,
        "generated_scenario_public_premise": "A hotel vanishes into fog.",
        "scenario_quality_summary": {
            "opening_scene_summary": "The guests find a missing ledger."
        },
        "party_quality_summary": {
            "investigator_public_summaries": [
                {"motivation": "prove the impossible has a witness"},
                {"motivation": "protect a missing friend"},
            ]
        },
        "timeline": [
            {
                "round_index": 1,
                "actor_id": "keeper",
                "event_kind": "kp_narration",
                "actor_role": "keeper",
                "keeper_response_type": "frame_scene",
                "scene_progression_tag": "opening_hook",
                "variant_action_profile_match": True,
                "previous_turn_link_present": False,
                "rule_cue_types": ["clue_discovered", "npc_reaction_shift"],
            },
            {
                "round_index": 1,
                "actor_id": "investigator-1",
                "event_kind": "player_intent",
                "actor_role": "player",
                "action_intent": "ask_npc",
                "scene_progression_tag": "testimony_collected",
                "variant_action_profile_match": True,
                "previous_turn_link_present": True,
                "rule_cue_types": [],
            },
            {
                "round_index": 2,
                "actor_id": "keeper",
                "event_kind": "kp_narration",
                "actor_role": "keeper",
                "keeper_response_type": "reveal_clue",
                "scene_progression_tag": "clue_progressed",
                "variant_action_profile_match": True,
                "previous_turn_link_present": True,
                "rule_cue_types": ["clue_missed_or_uncertain"],
            },
            {
                "round_index": 2,
                "actor_id": "investigator-1",
                "event_kind": "player_intent",
                "actor_role": "player",
                "action_intent": "inspect_scene",
                "scene_progression_tag": "object_examined",
                "variant_action_profile_match": True,
                "previous_turn_link_present": True,
                "rule_cue_types": [],
            },
        ],
        "rule_cue_summary": {
            "cue_count": 3,
            "cue_types": ["clue_discovered", "npc_reaction_shift"],
            "clue_progression": {
                "discovered_clue_refs": ["clue-brass-key"],
                "uncertain_clue_refs": ["clue-locked-register"],
            },
        },
        "battle_log_summary": {
            "battle_log_summary_present": True,
            "round_next_hook_present": True,
        },
        "round_battle_logs": [
            {
                "round_index": 1,
                "round_battle_log_summary": "Round 1 public-safe summary",
                "round_next_hook": "Follow the next public clue.",
            }
        ],
        "operator_replay_highlights": [
            {"highlight_type": "opening_hook"},
            {"highlight_type": "player_reasoning"},
        ],
        "operator_handoff_notes": ["Review public highlights before handoff."],
        "operator_attention_items": [
            "run_quality_label=demo-ready",
            "operator_highlight_count=2",
            "requires_human_review_for_handoff=true",
        ],
        "observer_summary": {"report_id": "observer-report-001"},
    }
