from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoActorPlan,
    AiSandboxFullAutoLoopPolicy,
    AiSandboxFullAutoMode,
    AiSandboxFullAutoRunPolicy,
    AiSandboxFullAutoRunRequest,
    AiSandboxFullAutoSafetyPolicy,
    AiSandboxFullAutoStopReason,
)
from coc_runner.application.ai_sandbox_generated_party_contract import (
    AiSandboxGeneratedInvestigatorProfileRef,
    AiSandboxGeneratedKpProfileRef,
    AiSandboxGeneratedModelBindingRef,
    AiSandboxGeneratedPartyArtifact,
    AiSandboxGeneratedPartyPolicy,
)
from coc_runner.application.ai_sandbox_generated_scenario_contract import (
    AiSandboxGeneratedClueGraphRef,
    AiSandboxGeneratedClueRef,
    AiSandboxGeneratedLocationRef,
    AiSandboxGeneratedNpcRef,
    AiSandboxGeneratedScenarioArtifact,
    AiSandboxGeneratedScenarioPolicy,
    AiSandboxScenarioElementKind,
    AiSandboxScenarioTextRef,
    AiSandboxScenarioVisibility,
    fingerprint_text,
)
from coc_runner.application.ai_sandbox_provider_full_auto_loop_service import (
    AiSandboxProviderFullAutoActorInput,
    AiSandboxProviderFullAutoLoopInput,
    AiSandboxProviderFullAutoLoopService,
    AiSandboxProviderFullAutoTurnOutput,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxSyntheticEventKind,
    AiSandboxSyntheticStatePolicy,
)


SERVICE = AiSandboxProviderFullAutoLoopService()
SCENARIO_POLICY = AiSandboxGeneratedScenarioPolicy()
PARTY_POLICY = AiSandboxGeneratedPartyPolicy()
STATE_POLICY = AiSandboxSyntheticStatePolicy()


class MockedFullAutoProviderTurnPort:
    def __init__(
        self,
        *,
        statuses: dict[tuple[int, str], str] | None = None,
        metadata_by_actor: dict[str, dict[str, str]] | None = None,
        safe_summary_by_actor: dict[str, str] | None = None,
        raw_provider_body: str | None = None,
        variant: str = "default",
    ) -> None:
        self.statuses = statuses or {}
        self.metadata_by_actor = metadata_by_actor or {}
        self.safe_summary_by_actor = safe_summary_by_actor or {}
        self.raw_provider_body = raw_provider_body
        self.variant = variant
        self.calls: list[AiSandboxProviderFullAutoActorInput] = []

    def run_actor_turn(
        self,
        actor_input: AiSandboxProviderFullAutoActorInput,
    ) -> AiSandboxProviderFullAutoTurnOutput:
        self.calls.append(actor_input)
        status = self.statuses.get((actor_input.round_index, actor_input.actor_id), "ok")
        return AiSandboxProviderFullAutoTurnOutput.build(
            actor_id=actor_input.actor_id,
            role=actor_input.role,
            round_index=actor_input.round_index,
            status=status,
            safe_summary=self.safe_summary_by_actor.get(
                actor_input.actor_id,
                f"safe-{self.variant}-{actor_input.round_index}-{actor_input.actor_id}",
            ),
            event_kind=(
                AiSandboxSyntheticEventKind.KP_NARRATION
                if actor_input.role == AiSandboxActorRole.KEEPER
                else AiSandboxSyntheticEventKind.PLAYER_INTENT
            ),
            metadata={
                "source": "mocked_full_auto_turn_port",
                **self.metadata_by_actor.get(actor_input.actor_id, {}),
            },
            raw_provider_body=self.raw_provider_body,
        )


def test_valid_one_kp_two_pl_two_rounds_calls_provider_in_order() -> None:
    result, port = _result(max_rounds=2)

    assert [call.actor_id for call in port.calls] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "keeper",
        "investigator-1",
        "investigator-2",
    ]
    assert result.provider_called_count == 6
    assert result.rounds_completed == 2


def test_valid_one_kp_four_pl_one_round() -> None:
    party = _party(("investigator-1", "investigator-2", "investigator-3", "investigator-4"))
    result, port = _result(party=party, max_rounds=1)

    assert [call.actor_id for call in port.calls] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
        "investigator-4",
    ]
    assert result.provider_called_count == 5


def test_player_turns_record_action_semantics_in_timeline() -> None:
    result, _ = _result(max_rounds=1, metadata={"variant": "locked-museum"})
    player_event = _timeline_event(result, "investigator-1")

    assert player_event.metadata["actor_role"] == "player"
    assert player_event.metadata["action_intent"] in {
        "inspect_object",
        "research_archive",
        "cross_check_clue",
        "test_hypothesis",
    }
    assert player_event.metadata["action_intent_zh"]
    assert player_event.metadata["action_choice_reason"]
    assert player_event.metadata["action_choice_reason_zh"]
    assert player_event.metadata["public_action_summary"]
    assert player_event.metadata["scene_progression_tag"] in {
        "object_examined",
        "evidence_linked",
        "clue_progressed",
    }
    assert player_event.metadata["scene_progression_tag_zh"]
    assert player_event.metadata["variant_action_profile_match"] == "true"
    assert player_event.metadata["previous_turn_link_present"] == "true"
    assert player_event.metadata["action_semantics_not_authoritative"] == "true"
    assert player_event.not_authoritative is True
    assert player_event.canonical_state_mutated is False


def test_keeper_turns_record_response_semantics_in_timeline() -> None:
    result, _ = _result(max_rounds=1, metadata={"variant": "midnight-train"})
    keeper_event = _timeline_event(result, "keeper")

    assert keeper_event.metadata["actor_role"] == "keeper"
    assert keeper_event.metadata["keeper_response_type"] in {
        "frame_scene",
        "raise_pressure",
        "shift_npc_reaction",
        "call_for_rule_cue",
    }
    assert keeper_event.metadata["keeper_response_type_zh"]
    assert keeper_event.metadata["keeper_response_reason"]
    assert keeper_event.metadata["keeper_response_reason_zh"]
    assert keeper_event.metadata["public_response_summary"]
    assert keeper_event.metadata["scene_progression_tag"]
    assert keeper_event.metadata["scene_progression_tag_zh"]
    assert keeper_event.metadata["variant_action_profile_match"] == "true"
    assert keeper_event.metadata["previous_turn_link_present"] == "false"
    assert keeper_event.metadata["action_semantics_not_authoritative"] == "true"
    assert keeper_event.not_authoritative is True
    assert keeper_event.canonical_state_mutated is False


def test_provider_validated_player_turn_semantics_override_timeline_metadata() -> None:
    port = MockedFullAutoProviderTurnPort(
        metadata_by_actor={
            "investigator-1": {
                "turn_contract_stage": "loop_turn",
                "turn_contract_error_code": "ok",
                "turn_contract_actor_id": "investigator-1",
                "turn_contract_actor_role": "player",
                "turn_contract_repair_attempted": "false",
                "turn_contract_repair_success": "false",
                "actor_role": "player",
                "action_intent": "press_for_truth",
                "action_intent_zh": "追问真相",
                "action_choice_reason": "Provider contract chose a social push.",
                "action_choice_reason_zh": "provider contract 选择社交施压。",
                "public_action_summary": "调查员追问证词矛盾。",
                "scene_progression_tag": "testimony_collected",
                "scene_progression_tag_zh": "取得证词",
                "raw_provider_body_persisted": "false",
            }
        }
    )
    result, _ = _result(
        max_rounds=1,
        port=port,
    )
    event = _timeline_event(result, "investigator-1")

    assert event.metadata["turn_contract_stage"] == "loop_turn"
    assert event.metadata["turn_contract_error_code"] == "ok"
    assert event.metadata["action_intent"] == "press_for_truth"
    assert event.metadata["action_choice_reason"] == "Provider contract chose a social push."
    assert event.metadata["scene_progression_tag"] == "testimony_collected"


def test_turn_contract_failure_diagnostics_reach_state_observer_and_history() -> None:
    port = MockedFullAutoProviderTurnPort(
        statuses={(1, "keeper"): "turn_json_missing_required_field"},
        metadata_by_actor={
            "keeper": {
                "turn_contract_stage": "loop_turn",
                "turn_contract_error_code": "turn_json_missing_required_field",
                "turn_contract_missing_fields": "keeper_response_type",
                "turn_contract_wrong_type_fields": "",
                "turn_contract_invalid_enum_fields": "",
                "turn_contract_repair_attempted": "true",
                "turn_contract_repair_success": "false",
                "turn_contract_actor_id": "keeper",
                "turn_contract_actor_role": "keeper",
                "raw_provider_body_persisted": "false",
            }
        },
    )
    result, _ = _result(
        max_rounds=1,
        port=port,
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.INVALID_JSON
    assert result.provider_called_count == 1
    assert "actor_output_status:turn_json_missing_required_field" in result.warnings
    assert result.final_state.metadata["turn_contract_stage"] == "loop_turn"
    assert (
        result.final_state.metadata["turn_contract_error_code"]
        == "turn_json_missing_required_field"
    )
    assert result.final_state.metadata["turn_contract_missing_fields"] == "keeper_response_type"
    assert result.final_state.metadata["raw_provider_body_persisted"] == "false"
    assert (
        result.observer_report.metadata["turn_contract_error_code"]
        == "turn_json_missing_required_field"
    )
    assert (
        result.run_history_snapshot.metadata["turn_contract_error_code"]
        == "turn_json_missing_required_field"
    )


def test_loop_payload_includes_action_semantics_summary() -> None:
    result, _ = _result(max_rounds=2, metadata={"variant": "fog-hotel"})
    payload = result.to_payload()
    summary = payload["action_semantics_summary"]

    assert payload["has_action_semantics"] is True
    assert summary["has_action_semantics"] is True
    assert summary["action_intent_distribution"]
    assert summary["keeper_response_distribution"]
    assert summary["scene_progression_distribution"]
    assert payload["player_action_diversity_count"] >= 2
    assert payload["scene_progression_count"] >= 2
    assert payload["action_repetition_count"] == 0
    assert payload["action_diversity_score"] >= 50
    assert payload["action_coherence_score"] >= 50
    assert payload["variant_action_profile_match"] is True
    assert payload["previous_turn_link_present"] is True
    assert summary["not_authoritative"] is True
    assert summary["canonical_state_mutated"] is False
    assert summary["db_written"] is False
    assert summary["review_enqueued"] is False
    assert summary["table_loop_used"] is False
    assert summary["behavior_memory_updated"] is False


def test_loop_payload_includes_public_safe_battle_log_summary() -> None:
    result, _ = _result(max_rounds=2, metadata={"variant": "locked-museum"})
    payload = result.to_payload()

    assert payload["battle_log_summary_present"] is True
    assert payload["round_next_hook_present"] is True
    assert payload["round_battle_logs"]
    assert payload["battle_log_turns"]
    assert payload["round_battle_logs"][0]["round_battle_log_summary"]
    assert payload["round_battle_logs"][0]["round_battle_log_summary_zh"]
    assert payload["round_battle_logs"][0]["round_next_hook"]
    assert payload["round_battle_logs"][0]["round_next_hook_zh"]
    assert payload["battle_log_turns"][0]["turn_readable_summary"]
    assert payload["battle_log_turns"][0]["turn_readable_summary_zh"]


def test_loop_payload_includes_operator_replay_highlights() -> None:
    result, _ = _result(max_rounds=2, metadata={"variant": "locked-museum"})
    payload = result.to_payload()

    assert payload["operator_replay_highlights"]
    assert payload["operator_replay_highlights_zh"]
    assert payload["operator_handoff_notes"]
    assert payload["operator_handoff_notes_zh"]
    assert payload["operator_attention_items"]
    assert payload["operator_attention_items_zh"]
    assert payload["operator_highlights_present"] is True
    assert payload["handoff_notes_present"] is True
    assert payload["operator_attention_item_count"] >= 2
    assert all(
        item["public_safe"] is True and item["not_authoritative"] is True
        for item in payload["operator_replay_highlights"]
    )


def test_variant_action_semantics_profiles_are_distinct() -> None:
    fog, _ = _result(max_rounds=1, metadata={"variant": "fog-hotel"})
    museum, _ = _result(max_rounds=1, metadata={"variant": "locked-museum"})
    train, _ = _result(max_rounds=1, metadata={"variant": "midnight-train"})

    distributions = {
        tuple(result.to_payload()["action_intent_distribution"].keys())
        for result in (fog, museum, train)
    }

    assert len(distributions) == 3


def test_player_action_intents_do_not_repeat_adjacent_for_same_actor() -> None:
    result, _ = _result(max_rounds=3, metadata={"variant": "locked-museum"})
    seen_by_actor: dict[str, list[str]] = {}
    for event in result.final_state.timeline_events:
        intent = event.metadata.get("action_intent")
        if intent:
            seen_by_actor.setdefault(event.actor_id, []).append(intent)

    assert seen_by_actor
    for intents in seen_by_actor.values():
        assert all(left != right for left, right in zip(intents, intents[1:]))


def test_actor_input_includes_round_strategy_and_anti_repeat_context() -> None:
    result, port = _result(max_rounds=3, metadata={"variant": "fog-hotel"})

    assert result.stop_reason == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED
    second_round_call = next(
        call
        for call in port.calls
        if call.actor_id == "investigator-1" and call.round_index == 2
    )
    metadata = dict(second_round_call.metadata or {})

    assert metadata["round_strategy_hint"]
    assert metadata["anti_repetition_hint_applied"] == "true"
    assert metadata["previous_action_context_included"] == "true"
    assert metadata["next_hook_context_included"] == "true"
    assert metadata["phase_aware_action_options"] == "true"
    assert metadata["phase_aware_action_option_list"]
    assert metadata["preferred_action_intent"]
    assert metadata["previous_actor_action_intent"]
    assert metadata["next_hook_context"]
    assert "previous_summary_fingerprint=" in metadata["previous_action_context"]
    assert metadata["ledger_context_included"] == "true"
    assert metadata["ledger_public_safe"] == "true"
    assert metadata["do_not_contradict_public_facts"] == "true"
    assert metadata["advance_one_open_question_if_possible"] == "true"
    assert metadata["open_questions_to_advance"]
    assert metadata["compact_ledger_context"]
    assert len(metadata["compact_ledger_context"].split(" | ")) <= 5
    assert metadata["npc_claim_context_included"] == "true"
    assert metadata["npc_claim_memory_public_safe"] == "true"
    assert metadata["npc_claim_memory_instruction"] == (
        "Use named NPC claim memory to maintain continuity."
    )
    assert (
        metadata["npc_claim_followup_instruction"]
        == "If asking/pressing an NPC, refer to a previous public claim when relevant."
    )
    assert metadata["npc_claim_contradiction_boundary"] == (
        "Do not treat possible contradictions as confirmed truth."
    )
    assert metadata["compact_npc_claim_context"]
    assert len(metadata["compact_npc_claim_context"].split(" | ")) <= 4
    assert metadata["clue_graph_context_included"] == "true"
    assert metadata["clue_graph_public_safe"] == "true"
    assert metadata["compact_clue_graph_context"]
    assert len(metadata["compact_clue_graph_context"].split(" | ")) <= 5
    assert metadata["clue_graph_advancement_instruction"] == (
        "Use clue graph context to advance one unresolved clue or open question."
    )
    assert metadata["clue_graph_truth_boundary"] == "Do not invent hidden truth."
    assert metadata["clue_graph_hypothesis_boundary"] == (
        "Treat clue relations as public hypotheses, not canonical truth."
    )


def test_loop_payload_includes_investigation_continuity_ledger() -> None:
    result, _ = _result(max_rounds=2, metadata={"variant": "fog-hotel"})
    payload = result.to_payload()

    assert payload["investigation_continuity_ledger"]["ledger_public_safe"] is True
    assert payload["ledger_updates_by_round"]
    assert payload["ledger_context_included"] is True
    assert payload["ledger_item_counts"]["open_question"] >= 1
    assert payload["open_question_count"] >= 1
    assert payload["clue_thread_count"] >= 1


def test_loop_payload_includes_npc_claim_memory() -> None:
    result, _ = _result(max_rounds=2, metadata={"variant": "fog-hotel"})
    payload = result.to_payload()

    assert payload["npc_claim_memory"]["npc_claim_memory_public_safe"] is True
    assert payload["npc_claim_memory_version"] == "1.0"
    assert payload["named_npcs"]
    assert payload["npc_claim_threads"]
    assert payload["npc_claim_updates_by_round"]
    assert payload["npc_claim_context_included"] is True
    assert payload["named_npc_count"] >= 1
    assert payload["npc_claim_count_total"] >= 1
    assert payload["npc_claim_followup_count"] >= 1
    assert payload["npc_claim_possible_contradiction_count"] >= 1


def test_loop_payload_includes_clue_graph_consistency() -> None:
    result, _ = _result(max_rounds=2, metadata={"variant": "fog-hotel"})
    payload = result.to_payload()

    assert payload["clue_graph_consistency"]["clue_graph_public_safe"] is True
    assert payload["clue_graph_version"] == "1.0"
    assert payload["clue_nodes"]
    assert payload["clue_edges"]
    assert payload["clue_graph_updates_by_round"]
    assert payload["clue_graph_context_included"] is True
    assert payload["clue_node_count"] >= 1
    assert payload["clue_edge_count"] >= 1
    assert payload["open_question_clue_link_count"] >= 1


def test_action_semantics_appear_in_observer_report_and_run_history() -> None:
    result, _ = _result(max_rounds=2, metadata={"variant": "midnight-train"})

    assert result.observer_report.metadata["has_action_semantics"] == "true"
    assert result.run_history_snapshot.metadata["has_action_semantics"] == "true"
    assert int(result.observer_report.metadata["player_action_diversity_count"]) >= 2
    assert int(result.run_history_snapshot.metadata["scene_progression_count"]) >= 2
    assert result.observer_report.metadata["action_repetition_count"] == "0"
    assert int(result.run_history_snapshot.metadata["action_diversity_score"]) >= 50
    assert int(result.observer_report.metadata["action_coherence_score"]) >= 50


def test_rejects_zero_pl() -> None:
    party = _party(())
    result, port = _result(party=party)

    assert port.calls == []
    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert "requires_at_least_two_pl" in result.warnings


def test_rejects_more_than_four_pl() -> None:
    party = _party(
        (
            "investigator-1",
            "investigator-2",
            "investigator-3",
            "investigator-4",
            "investigator-5",
        )
    )
    result, port = _result(party=party)

    assert port.calls == []
    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert "requires_at_most_four_pl" in result.warnings


def test_rejects_missing_kp() -> None:
    party = _party(kp_profile=None)
    result, port = _result(party=party)

    assert port.calls == []
    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert "requires_exactly_one_kp" in result.warnings


def test_rejects_duplicate_actor_ids() -> None:
    party = _party()
    actors = PARTY_POLICY.to_full_auto_actor_plans(party)
    duplicate = AiSandboxFullAutoActorPlan.build(
        actor_id="investigator-1",
        display_name="Duplicate",
        role=AiSandboxActorRole.PLAYER,
        order=9,
        model_profile_id="profile-investigator-1",
        public_profile_fingerprint="fp-public-duplicate",
        private_profile_fingerprint="fp-private-duplicate",
        visibility_scope="actor_private",
        is_ai_controlled=True,
    )
    result, port = _result(party=party, run_plan=_plan(party=party, actors=(*actors, duplicate)))

    assert port.calls == []
    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert "duplicate_actor_id" in result.warnings


def test_max_rounds_enforced() -> None:
    result, port = _result(max_rounds=3)

    assert result.rounds_completed == 3
    assert result.stop_reason == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED
    assert len(port.calls) == 9


def test_kp_failure_skips_pls() -> None:
    result, port = _result(
        port=MockedFullAutoProviderTurnPort(statuses={(1, "keeper"): "provider_error"})
    )

    assert [call.actor_id for call in port.calls] == ["keeper"]
    assert result.stop_reason == AiSandboxFullAutoStopReason.PROVIDER_ERROR


def test_pl1_failure_skips_remaining_pls() -> None:
    result, port = _result(
        port=MockedFullAutoProviderTurnPort(statuses={(1, "investigator-1"): "provider_error"})
    )

    assert [call.actor_id for call in port.calls] == ["keeper", "investigator-1"]
    assert result.stop_reason == AiSandboxFullAutoStopReason.PROVIDER_ERROR


def test_timeout_maps_to_safe_stop() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(statuses={(1, "keeper"): "timeout"})
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.TIMEOUT


def test_invalid_output_maps_to_safe_stop() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(safe_summary_by_actor={"keeper": ""})
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.INVALID_JSON
    assert "invalid_output" in result.warnings


def test_unsafe_marker_maps_to_safety_stop() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            safe_summary_by_actor={"keeper": "raw_context"},
        )
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert any("raw_marker_rejected" in warning for warning in result.warnings)


def test_repeated_action_loop_maps_to_stop() -> None:
    result, port = _result(
        max_rounds=2,
        port=MockedFullAutoProviderTurnPort(safe_summary_by_actor={"keeper": "repeat"}),
    )

    assert [call.actor_id for call in port.calls] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "keeper",
    ]
    assert result.stop_reason == AiSandboxFullAutoStopReason.REPEATED_ACTION_LOOP


@pytest.mark.parametrize(
    ("status", "expected"),
    (
        ("dice_required", AiSandboxFullAutoStopReason.DICE_REQUIRED),
        ("combat_or_san_required", AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED),
        ("user_pause", AiSandboxFullAutoStopReason.USER_PAUSE),
    ),
)
def test_explicit_stop_status_preserved(
    status: str,
    expected: AiSandboxFullAutoStopReason,
) -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(statuses={(1, "keeper"): status})
    )

    assert result.stop_reason == expected


def test_records_informational_clue_discovered_cue_without_stopping() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={
                "keeper": {
                    "rule_cue": "clue_discovered",
                    "discovered_clue_refs": "clue-ledger",
                }
            }
        )
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED
    assert result.final_state.metadata["discovered_clue_refs"] == "clue-ledger"
    assert "clue_discovered" in result.final_state.metadata["rule_cue_types"]


def test_records_npc_reaction_shift_cue_without_stopping() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={
                "keeper": {
                    "rule_cue": "npc_reaction_shift",
                    "npc_ref": "npc-innkeeper",
                }
            }
        )
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED
    assert "npc_reaction_shift" in result.final_state.metadata["rule_cue_types"]


def test_dice_required_rule_cue_stops_safely() -> None:
    result, port = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={"keeper": {"rule_cue": "dice_required"}}
        )
    )

    assert [call.actor_id for call in port.calls] == ["keeper"]
    assert result.stop_reason == AiSandboxFullAutoStopReason.DICE_REQUIRED
    assert result.not_authoritative is True
    assert result.canonical_state_mutated is False


def test_san_check_rule_cue_maps_to_combat_or_san_required() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={"keeper": {"rule_cue": "san_check_suggested"}}
        )
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED


def test_combat_or_chase_rule_cue_maps_to_combat_or_san_required() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={"keeper": {"rule_cue": "combat_or_chase_possible"}}
        )
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED


def test_keeper_adjudication_rule_cue_stops_safely() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={"keeper": {"rule_cue": "keeper_adjudication_needed"}}
        )
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.MANUAL_REVIEW_REQUIRED


def test_clue_progression_tracks_uncertain_clue_refs() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={
                "investigator-1": {
                    "rule_cue": "clue_missed_or_uncertain",
                    "uncertain_clue_refs": "clue-basement-list",
                }
            }
        )
    )

    assert result.final_state.metadata["uncertain_clue_refs"] == "clue-basement-list"


def test_clue_progression_never_exposes_raw_kp_truth() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={
                "keeper": {
                    "rule_cue": "clue_discovered",
                    "discovered_clue_refs": "clue-basement-list",
                }
            }
        )
    )
    text = _payload_text(
        {
            "metadata": result.final_state.metadata,
            "observer": result.observer_report.metadata,
            "history": result.run_history_snapshot.metadata,
        }
    )

    assert "raw" not in text.casefold()
    assert "fp-clue-kp-basement-list" not in text


def test_remaining_core_clue_count_is_metadata_only() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={
                "keeper": {
                    "rule_cue": "clue_discovered",
                    "discovered_clue_refs": "clue-ledger",
                }
            }
        )
    )

    assert result.final_state.metadata["remaining_core_clue_count"] == "1"


def test_rule_cues_appear_in_timeline_observer_and_history() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={
                "keeper": {
                    "rule_cues": "clue_discovered,npc_reaction_shift",
                    "discovered_clue_refs": "clue-ledger",
                    "npc_ref": "npc-innkeeper",
                }
            }
        )
    )

    assert "clue_discovered" in result.final_state.timeline_events[0].metadata["rule_cue_types"]
    assert "clue_discovered" in result.observer_report.metadata["rule_cue_types"]
    assert "clue_discovered" in result.run_history_snapshot.metadata["rule_cue_types"]


def test_rule_cue_fingerprint_changes_when_safe_cue_changes() -> None:
    first, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={"keeper": {"rule_cue": "clue_discovered"}}
        )
    )
    second, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={"keeper": {"rule_cue": "npc_reaction_shift"}}
        )
    )

    assert first.run_fingerprint != second.run_fingerprint


def test_rule_cue_fingerprint_changes_when_discovered_clue_refs_change() -> None:
    first, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={
                "keeper": {
                    "rule_cue": "clue_discovered",
                    "discovered_clue_refs": "clue-ledger",
                }
            }
        )
    )
    second, _ = _result(
        port=MockedFullAutoProviderTurnPort(
            metadata_by_actor={
                "keeper": {
                    "rule_cue": "clue_discovered",
                    "discovered_clue_refs": "clue-basement-list",
                }
            }
        )
    )

    assert first.run_fingerprint != second.run_fingerprint


def test_no_raw_provider_output_in_state_timeline_or_history() -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(raw_provider_body="RAW_BODY_SHOULD_NOT_APPEAR")
    )
    text = _payload_text(
        {
            "state": result.final_state.to_payload(),
            "history": result.run_history_snapshot.to_payload(),
            "report": result.observer_report.to_payload(),
        }
    )

    assert "RAW_BODY_SHOULD_NOT_APPEAR" not in text


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_rejects_forbidden_provider_output_markers(marker: str) -> None:
    result, _ = _result(
        port=MockedFullAutoProviderTurnPort(metadata_by_actor={"keeper": {"bad": marker}})
    )
    runtime_payload = {
        "state": result.final_state.to_payload(),
        "history": result.run_history_snapshot.to_payload(),
        "report": result.observer_report.to_payload(),
        "actor_outputs": [output.to_payload() for output in result.actor_outputs],
    }

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert marker not in _payload_text(runtime_payload)


def test_synthetic_timeline_validates_under_phase18e_contract() -> None:
    result, _ = _result(max_rounds=2)

    assert STATE_POLICY.validate_state(result.final_state).is_valid


def test_run_history_snapshot_is_not_canonical() -> None:
    result, _ = _result()

    assert result.run_history_snapshot.not_canonical_session_snapshot is True


def test_result_is_non_authoritative() -> None:
    assert _result()[0].not_authoritative is True


def test_canonical_state_mutated_false() -> None:
    result, _ = _result()

    assert result.canonical_state_mutated is False
    assert result.final_state.canonical_state_mutated is False


def test_db_written_false() -> None:
    assert _result()[0].db_written is False


def test_review_enqueued_false() -> None:
    assert _result()[0].review_enqueued is False


def test_table_loop_used_false() -> None:
    assert _result()[0].table_loop_used is False


def test_behavior_memory_updated_false() -> None:
    assert _result()[0].behavior_memory_updated is False


def test_provider_port_call_count_deterministic() -> None:
    first, _ = _result(max_rounds=2)
    second, _ = _result(max_rounds=2)

    assert first.provider_called_count == second.provider_called_count == 6


def test_no_retry_by_default() -> None:
    result, port = _result(
        port=MockedFullAutoProviderTurnPort(statuses={(1, "keeper"): "provider_error"})
    )

    assert result.retry_count == 0
    assert len(port.calls) == 1


def test_deterministic_fingerprint() -> None:
    first, _ = _result(port=MockedFullAutoProviderTurnPort(variant="same"))
    second, _ = _result(port=MockedFullAutoProviderTurnPort(variant="same"))

    assert first.run_fingerprint == second.run_fingerprint
    assert first.final_state.state_fingerprint == second.final_state.state_fingerprint


def test_changing_provider_safe_summary_changes_fingerprint() -> None:
    first, _ = _result(port=MockedFullAutoProviderTurnPort(variant="first"))
    second, _ = _result(port=MockedFullAutoProviderTurnPort(variant="second"))

    assert first.run_fingerprint != second.run_fingerprint
    assert first.final_state.state_fingerprint != second.final_state.state_fingerprint


def test_source_has_no_real_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_provider_full_auto_loop_service.py"
    ).read_text(encoding="utf-8")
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


def _scenario(**overrides: Any) -> AiSandboxGeneratedScenarioArtifact:
    public_premise = "A fogbound guesthouse has old debts and a missing guest."
    data: dict[str, Any] = {
        "scenario_id": "scenario-provider-full-auto",
        "title": "Fogbound Guesthouse",
        "language": "zh-CN",
        "public_premise": public_premise,
        "public_premise_fingerprint": fingerprint_text(public_premise),
        "kp_only_truth_fingerprint": "fp-kp-only-truth",
        "opening_scene_ref": AiSandboxScenarioTextRef.build(
            ref_id="opening-room",
            visibility=AiSandboxScenarioVisibility.PUBLIC,
            text_fingerprint="fp-opening-scene",
            summary="Investigators arrive at the fogbound lobby.",
            language="zh-CN",
            metadata={"kind": AiSandboxScenarioElementKind.OPENING_SCENE.value},
        ),
        "location_refs": (
            AiSandboxGeneratedLocationRef.build(
                location_id="loc-lobby",
                display_name="Fogbound Guesthouse Lobby",
                public_description_fingerprint="fp-location-public-lobby",
                kp_only_notes_fingerprint="fp-location-kp-lobby",
                tags=("arrival",),
            ),
        ),
        "npc_refs": (
            AiSandboxGeneratedNpcRef.build(
                npc_id="npc-innkeeper",
                display_name="Innkeeper Qin",
                public_description_fingerprint="fp-npc-public-qin",
                kp_only_motivation_fingerprint="fp-npc-kp-qin",
            ),
        ),
        "clue_refs": (
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-ledger",
                display_name="Old ledger page",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-clue-public-ledger",
                kp_only_truth_fingerprint="fp-clue-kp-ledger",
                discovery_conditions_fingerprint="fp-discovery-ledger",
                source_location_ids=("loc-lobby",),
                related_npc_ids=("npc-innkeeper",),
            ),
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-basement-list",
                display_name="Basement list",
                visibility=AiSandboxScenarioVisibility.HIDDEN,
                public_text_fingerprint=None,
                kp_only_truth_fingerprint="fp-clue-kp-basement-list",
                discovery_conditions_fingerprint="fp-discovery-basement-list",
                source_location_ids=("loc-lobby",),
                related_npc_ids=("npc-innkeeper",),
            ),
        ),
        "clue_graph_ref": AiSandboxGeneratedClueGraphRef.build(
            graph_id="graph-guesthouse",
            clue_ids=("clue-ledger", "clue-basement-list", "clue-broken-clock"),
            edge_fingerprint="fp-clue-graph-edges",
            required_core_clue_ids=("clue-ledger", "clue-basement-list"),
        ),
        "red_herring_refs": (
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-broken-clock",
                display_name="Broken lobby clock",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-red-public-clock",
                kp_only_truth_fingerprint="fp-red-kp-clock",
                discovery_conditions_fingerprint="fp-discovery-clock",
                source_location_ids=("loc-lobby",),
                related_npc_ids=("npc-innkeeper",),
            ),
        ),
        "content_notes": (
            AiSandboxScenarioTextRef.build(
                ref_id="content-note-1",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                text_fingerprint="fp-content-note-1",
                summary="Low-intensity horror.",
                language="zh-CN",
            ),
        ),
        "player_facing_seed_fingerprint": "fp-player-facing-seed",
        "generation_profile_id": "local-fake",
        "metadata": {"phase": "24a"},
    }
    data.update(overrides)
    return AiSandboxGeneratedScenarioArtifact.build(**data)


def _binding(binding_id: str, model_profile_id: str) -> AiSandboxGeneratedModelBindingRef:
    return AiSandboxGeneratedModelBindingRef.build(
        binding_id=binding_id,
        model_profile_id=model_profile_id,
        provider_kind="mocked_provider",
        model_name_fingerprint=f"fp-model-{binding_id}",
        temperature_profile="balanced",
        max_output_tokens=700,
        metadata={"profile_kind": "sandbox_test"},
    )


def _investigator(actor_id: str) -> AiSandboxGeneratedInvestigatorProfileRef:
    return AiSandboxGeneratedInvestigatorProfileRef.build(
        actor_id=actor_id,
        display_name=f"调查员 {actor_id}",
        archetype="archivist",
        occupation="librarian",
        public_background_fingerprint=f"fp-public-{actor_id}",
        private_background_fingerprint=f"fp-private-{actor_id}",
        motivation_fingerprint=f"fp-motivation-{actor_id}",
        model_binding_id=f"binding-{actor_id}",
        risk_tolerance="medium",
        social_style="careful",
        investigation_style="evidence_first",
        skill_focus_tags=("library_use",),
        relationship_hook_fingerprint=f"fp-hook-{actor_id}",
        language="zh-CN",
    )


def _party(
    actor_ids: tuple[str, ...] = ("investigator-1", "investigator-2"),
    **overrides: Any,
) -> AiSandboxGeneratedPartyArtifact:
    investigators = tuple(_investigator(actor_id) for actor_id in actor_ids)
    data: dict[str, Any] = {
        "party_id": "party-provider-full-auto",
        "language": "zh-CN",
        "kp_profile": AiSandboxGeneratedKpProfileRef.build(
            actor_id="keeper",
            display_name="AI KP",
            public_style_fingerprint="fp-kp-public-style",
            kp_only_style_fingerprint="fp-kp-only-style",
            model_binding_id="binding-kp",
            language="zh-CN",
        ),
        "investigator_profiles": investigators,
        "model_bindings": (
            _binding("binding-kp", "profile-kp"),
            *(_binding(f"binding-{actor_id}", f"profile-{actor_id}") for actor_id in actor_ids),
        ),
        "party_public_summary_fingerprint": "fp-party-public-summary",
        "party_private_summary_fingerprint": "fp-party-private-summary",
        "generation_profile_id": "party-generator-fake",
        "metadata": {"phase": "24a"},
    }
    data.update(overrides)
    return AiSandboxGeneratedPartyArtifact.build(**data)


def _loop_policy(max_rounds: int = 2, **overrides: Any) -> AiSandboxFullAutoLoopPolicy:
    data = {
        "max_rounds": max_rounds,
        "max_investigators": 4,
        "allow_ai_kp": True,
        "allow_ai_players": True,
        "stop_on_safety": True,
        "stop_on_combat_or_san": True,
        "stop_on_dice_required": True,
        "stop_on_repeated_action_loop": True,
        "drift_warning_ack": True,
        "sandbox_only_ack": True,
        "non_authoritative_ack": True,
    }
    data.update(overrides)
    return AiSandboxFullAutoLoopPolicy(**data)


def _safety_policy() -> AiSandboxFullAutoSafetyPolicy:
    return AiSandboxFullAutoSafetyPolicy(
        require_visibility_validation=True,
        require_secret_scan=True,
        require_raw_output_sanitization=True,
        require_human_review_for_handoff=True,
        forbid_canonical_mutation=True,
        forbid_auto_approve=True,
        forbid_table_loop=True,
    )


def _plan(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact | None = None,
    party: AiSandboxGeneratedPartyArtifact | None = None,
    actors: tuple[AiSandboxFullAutoActorPlan, ...] | None = None,
    max_rounds: int = 2,
) -> Any:
    scenario_artifact = scenario or _scenario()
    party_artifact = party or _party()
    request = AiSandboxFullAutoRunRequest.build(
        run_id="provider-full-auto-run-001",
        mode=AiSandboxFullAutoMode.PROVIDER_BACKED_SANDBOX,
        scenario_ref=SCENARIO_POLICY.to_full_auto_scenario_ref(scenario_artifact),
        party_ref=PARTY_POLICY.to_full_auto_party_ref(party_artifact),
        actors=actors or PARTY_POLICY.to_full_auto_actor_plans(party_artifact),
        model_profiles=PARTY_POLICY.to_full_auto_model_profile_refs(party_artifact),
        loop_policy=_loop_policy(max_rounds=max_rounds),
        safety_policy=_safety_policy(),
        output_dir="build-artifacts/local-model-baseline/phase24a",
        requested_by="test",
        metadata={"phase": "24a"},
    )
    return AiSandboxFullAutoRunPolicy().build_plan(request)


def _input(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact | None = None,
    party: AiSandboxGeneratedPartyArtifact | None = None,
    run_plan: Any | None = None,
    port: MockedFullAutoProviderTurnPort | None = None,
    max_rounds: int = 2,
    metadata: dict[str, Any] | None = None,
) -> tuple[AiSandboxProviderFullAutoLoopInput, MockedFullAutoProviderTurnPort]:
    scenario_artifact = scenario or _scenario()
    party_artifact = party or _party()
    mocked_port = port or MockedFullAutoProviderTurnPort()
    return (
        AiSandboxProviderFullAutoLoopInput.build(
            run_plan=run_plan
            or _plan(
                scenario=scenario_artifact,
                party=party_artifact,
                max_rounds=max_rounds,
            ),
            scenario_artifact=scenario_artifact,
            party_artifact=party_artifact,
            provider_turn_port=mocked_port,
            metadata=metadata or {},
        ),
        mocked_port,
    )


def _result(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact | None = None,
    party: AiSandboxGeneratedPartyArtifact | None = None,
    run_plan: Any | None = None,
    port: MockedFullAutoProviderTurnPort | None = None,
    max_rounds: int = 2,
    metadata: dict[str, Any] | None = None,
):
    service_input, mocked_port = _input(
        scenario=scenario,
        party=party,
        run_plan=run_plan,
        port=port,
        max_rounds=max_rounds,
        metadata=metadata,
    )
    return SERVICE.run(service_input), mocked_port


def _payload_text(payload: object) -> str:
    if hasattr(payload, "to_payload"):
        payload = payload.to_payload()
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)


def _timeline_event(result: Any, actor_id: str) -> Any:
    return next(
        event for event in result.final_state.timeline_events if event.actor_id == actor_id
    )
