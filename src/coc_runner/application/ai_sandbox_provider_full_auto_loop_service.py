from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoRunPlan,
    AiSandboxFullAutoStopReason,
    stable_fingerprint,
)
from coc_runner.application.ai_sandbox_clue_graph_consistency import (
    build_clue_graph_consistency,
    build_compact_clue_graph_prompt_context,
)
from coc_runner.application.ai_sandbox_investigation_continuity_ledger import (
    build_compact_ledger_prompt_context,
    build_investigation_continuity_ledger,
    build_ledger_updates_by_round,
    ledger_item_counts,
)
from coc_runner.application.ai_sandbox_npc_claim_memory import (
    build_compact_npc_claim_prompt_context,
    build_npc_claim_memory,
)
from coc_runner.application.ai_sandbox_coc_rule_cue_contract import (
    AiSandboxCocRuleCue,
    AiSandboxCocRuleCueType,
    AiSandboxCocRuleCueSummary,
    build_rule_cues_from_metadata,
    rule_cue_metadata,
    stop_reason_for_rule_cues,
)
from coc_runner.application.ai_sandbox_generated_party_contract import (
    AiSandboxGeneratedPartyArtifact,
    AiSandboxGeneratedPartyPolicy,
)
from coc_runner.application.ai_sandbox_generated_scenario_contract import (
    AiSandboxGeneratedScenarioArtifact,
    AiSandboxGeneratedScenarioPolicy,
    AiSandboxScenarioVisibility,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_replay_battle_log import (
    build_replay_battle_log,
)
from coc_runner.application.ai_sandbox_replay_highlights import (
    build_operator_replay_highlights,
)
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxObserverReportSnapshot,
    AiSandboxProposedConsequence,
    AiSandboxRunHistorySnapshot,
    AiSandboxSyntheticActorState,
    AiSandboxSyntheticClueExposure,
    AiSandboxSyntheticClueExposureState,
    AiSandboxSyntheticEventKind,
    AiSandboxSyntheticMemoryEntry,
    AiSandboxSyntheticSandboxState,
    AiSandboxSyntheticStatePolicy,
    AiSandboxSyntheticTimelineEvent,
    AiSandboxSyntheticVisibility,
)
from coc_runner.application.ai_sandbox_turn_action_semantics import (
    ACTION_SEMANTIC_METADATA_KEYS,
    build_turn_action_semantics,
    summarize_action_semantics,
    turn_action_semantics_metadata,
)


JsonObject = dict[str, Any]

_MAX_METADATA_ITEMS = 64
_MAX_METADATA_VALUE_LENGTH = 240

PROMPT_CONTEXT_METADATA_KEYS = (
    "round_strategy_hint",
    "anti_repetition_hint_applied",
    "previous_action_context_included",
    "next_hook_context_included",
    "phase_aware_action_options",
    "phase_aware_action_option_list",
    "preferred_action_intent",
    "preferred_keeper_response_type",
    "previous_actor_action_intent",
    "previous_keeper_response_type",
    "previous_actor_scene_progression_tag",
    "next_hook_context",
    "ledger_context_included",
    "ledger_public_safe",
    "known_public_facts",
    "npc_claims_to_consider",
    "open_questions_to_advance",
    "possible_contradictions_to_check",
    "next_investigation_priorities",
    "compact_ledger_context",
    "do_not_contradict_public_facts",
    "advance_one_open_question_if_possible",
    "public_ledger_instruction",
    "npc_claim_context_included",
    "npc_claim_memory_public_safe",
    "npc_claim_memory_version",
    "named_npc_count",
    "npc_claim_count_total",
    "npc_claim_followup_count",
    "npc_claim_possible_contradiction_count",
    "compact_npc_claim_context",
    "npc_claim_memory_instruction",
    "npc_claim_followup_instruction",
    "npc_claim_contradiction_boundary",
    "npc_claim_secret_boundary",
    "npc_claim_advancement_instruction",
    "clue_graph_context_included",
    "clue_graph_public_safe",
    "clue_graph_version",
    "clue_node_count",
    "clue_edge_count",
    "orphan_clue_count",
    "compact_clue_graph_context",
    "clue_graph_advancement_instruction",
    "clue_graph_truth_boundary",
    "clue_graph_hypothesis_boundary",
    "clue_graph_action_instruction",
)


@dataclass(frozen=True)
class AiSandboxProviderFullAutoActorInput:
    run_id: str
    actor_id: str
    role: AiSandboxActorRole
    actor_order: int
    round_index: int
    scenario_id: str
    party_id: str
    context_fingerprint: str
    visible_context_summary_fingerprint: str
    synthetic_state_fingerprint: str
    private_context_fingerprint: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        run_id: str,
        actor_id: str,
        role: AiSandboxActorRole | str,
        actor_order: int,
        round_index: int,
        scenario_id: str,
        party_id: str,
        context_fingerprint: str,
        visible_context_summary_fingerprint: str,
        synthetic_state_fingerprint: str,
        private_context_fingerprint: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxProviderFullAutoActorInput":
        return cls(
            run_id=_normalize_text(run_id),
            actor_id=_normalize_text(actor_id),
            role=_coerce_role(role),
            actor_order=int(actor_order),
            round_index=int(round_index),
            scenario_id=_normalize_text(scenario_id),
            party_id=_normalize_text(party_id),
            context_fingerprint=_normalize_text(context_fingerprint),
            visible_context_summary_fingerprint=_normalize_text(
                visible_context_summary_fingerprint
            ),
            synthetic_state_fingerprint=_normalize_text(synthetic_state_fingerprint),
            private_context_fingerprint=_normalize_optional_text(private_context_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "run_id": self.run_id,
            "actor_id": self.actor_id,
            "role": self.role.value,
            "actor_order": self.actor_order,
            "round_index": self.round_index,
            "scenario_id": self.scenario_id,
            "party_id": self.party_id,
            "context_fingerprint": self.context_fingerprint,
            "visible_context_summary_fingerprint": self.visible_context_summary_fingerprint,
            "private_context_fingerprint": self.private_context_fingerprint,
            "synthetic_state_fingerprint": self.synthetic_state_fingerprint,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxProviderFullAutoTurnOutput:
    actor_id: str
    role: AiSandboxActorRole
    round_index: int
    status: str
    safe_summary: str
    stop_reason: AiSandboxFullAutoStopReason | None = None
    event_kind: AiSandboxSyntheticEventKind | None = None
    metadata: Mapping[str, str] | None = None
    raw_provider_body: str | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        actor_id: str,
        role: AiSandboxActorRole | str,
        round_index: int,
        status: str = "ok",
        safe_summary: str,
        stop_reason: AiSandboxFullAutoStopReason | str | None = None,
        event_kind: AiSandboxSyntheticEventKind | str | None = None,
        metadata: Mapping[str, Any] | None = None,
        raw_provider_body: str | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxProviderFullAutoTurnOutput":
        return cls(
            actor_id=_normalize_text(actor_id),
            role=_coerce_role(role),
            round_index=int(round_index),
            status=_normalize_text(status) or "ok",
            safe_summary=_normalize_text(safe_summary),
            stop_reason=_coerce_stop_reason(stop_reason),
            event_kind=_coerce_event_kind(event_kind) if event_kind is not None else None,
            metadata=_normalize_metadata(metadata or {}),
            raw_provider_body=_normalize_optional_text(raw_provider_body),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def __post_init__(self) -> None:
        object.__setattr__(self, "not_authoritative", True)
        object.__setattr__(self, "canonical_state_mutated", False)

    def to_payload(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "role": self.role.value,
            "round_index": self.round_index,
            "status": self.status,
            "safe_summary": self.safe_summary,
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "event_kind": self.event_kind.value if self.event_kind else None,
            "metadata": dict(self.metadata or {}),
            "raw_provider_body": self.raw_provider_body,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxProviderFullAutoSafeActorOutput:
    actor_id: str
    role: AiSandboxActorRole
    round_index: int
    status: str
    event_kind: AiSandboxSyntheticEventKind
    safe_summary_fingerprint: str
    proposed_event_fingerprint: str
    validation_fingerprint: str
    stop_reason: AiSandboxFullAutoStopReason | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "not_authoritative", True)
        object.__setattr__(self, "canonical_state_mutated", False)

    def to_payload(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "role": self.role.value,
            "round_index": self.round_index,
            "status": self.status,
            "event_kind": self.event_kind.value,
            "safe_summary_fingerprint": self.safe_summary_fingerprint,
            "proposed_event_fingerprint": self.proposed_event_fingerprint,
            "validation_fingerprint": self.validation_fingerprint,
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


class AiSandboxProviderFullAutoTurnPort(Protocol):
    def run_actor_turn(
        self,
        actor_input: AiSandboxProviderFullAutoActorInput,
    ) -> AiSandboxProviderFullAutoTurnOutput:
        ...


@dataclass(frozen=True)
class AiSandboxProviderFullAutoLoopInput:
    run_plan: AiSandboxFullAutoRunPlan
    scenario_artifact: AiSandboxGeneratedScenarioArtifact
    party_artifact: AiSandboxGeneratedPartyArtifact
    provider_turn_port: AiSandboxProviderFullAutoTurnPort
    initial_state: AiSandboxSyntheticSandboxState | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        run_plan: AiSandboxFullAutoRunPlan,
        scenario_artifact: AiSandboxGeneratedScenarioArtifact,
        party_artifact: AiSandboxGeneratedPartyArtifact,
        provider_turn_port: AiSandboxProviderFullAutoTurnPort,
        initial_state: AiSandboxSyntheticSandboxState | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxProviderFullAutoLoopInput":
        return cls(
            run_plan=run_plan,
            scenario_artifact=scenario_artifact,
            party_artifact=party_artifact,
            provider_turn_port=provider_turn_port,
            initial_state=initial_state,
            metadata=_normalize_metadata(metadata or {}),
        )


@dataclass(frozen=True)
class AiSandboxProviderFullAutoLoopResult:
    run_id: str
    final_state: AiSandboxSyntheticSandboxState
    observer_report: AiSandboxObserverReportSnapshot
    run_history_snapshot: AiSandboxRunHistorySnapshot
    actor_inputs: tuple[AiSandboxProviderFullAutoActorInput, ...]
    actor_outputs: tuple[AiSandboxProviderFullAutoSafeActorOutput, ...]
    actor_call_order: tuple[str, ...]
    stop_reason: AiSandboxFullAutoStopReason
    provider_called_count: int
    rounds_completed: int
    warnings: tuple[str, ...]
    run_fingerprint: str
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    requires_human_review_for_handoff: bool = True
    retry_count: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "not_authoritative", True)
        object.__setattr__(self, "canonical_state_mutated", False)
        object.__setattr__(self, "db_written", False)
        object.__setattr__(self, "review_enqueued", False)
        object.__setattr__(self, "table_loop_used", False)
        object.__setattr__(self, "behavior_memory_updated", False)
        object.__setattr__(self, "requires_human_review_for_handoff", True)
        object.__setattr__(self, "retry_count", 0)

    def to_payload(self) -> JsonObject:
        action_semantics_summary = summarize_action_semantics(
            self.final_state.timeline_events
        )
        battle_log = build_replay_battle_log(
            self.final_state.timeline_events,
            variant=str((self.final_state.metadata or {}).get("variant") or "fog-hotel"),
            clue_progression_labels=_csv_metadata(
                (self.final_state.metadata or {}).get("discovered_clue_refs")
            ),
            rule_cue_labels=_csv_metadata(
                (self.final_state.metadata or {}).get("rule_cue_types")
            ),
        )
        operator_highlights = build_operator_replay_highlights(
            variant=str((self.final_state.metadata or {}).get("variant") or "fog-hotel"),
            timeline=self.final_state.timeline_events,
            battle_log_summary=battle_log.to_payload(),
            round_battle_logs=[row.to_payload() for row in battle_log.rounds],
            telemetry={},
        )
        highlights_payload = operator_highlights.to_payload()
        variant = str((self.final_state.metadata or {}).get("variant") or "fog-hotel")
        continuity_ledger = build_investigation_continuity_ledger(
            self.final_state.timeline_events,
            variant=variant,
        )
        ledger_updates = build_ledger_updates_by_round(
            self.final_state.timeline_events,
            variant=variant,
        )
        counts = ledger_item_counts(continuity_ledger)
        npc_claim_memory = build_npc_claim_memory(
            self.final_state.timeline_events,
            continuity_ledger=continuity_ledger,
            variant=variant,
        )
        clue_graph = build_clue_graph_consistency(
            self.final_state.timeline_events,
            continuity_ledger=continuity_ledger,
            npc_claim_memory=npc_claim_memory,
            variant=variant,
        )
        return {
            "run_id": self.run_id,
            "final_state": self.final_state.to_payload(),
            "observer_report": self.observer_report.to_payload(),
            "run_history_snapshot": self.run_history_snapshot.to_payload(),
            "actor_inputs": [actor_input.to_payload() for actor_input in self.actor_inputs],
            "actor_outputs": [output.to_payload() for output in self.actor_outputs],
            "actor_call_order": list(self.actor_call_order),
            "stop_reason": self.stop_reason.value,
            "provider_called_count": self.provider_called_count,
            "rounds_completed": self.rounds_completed,
            "warnings": list(self.warnings),
            "run_fingerprint": self.run_fingerprint,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
            "requires_human_review_for_handoff": self.requires_human_review_for_handoff,
            "retry_count": self.retry_count,
            "action_semantics_summary": action_semantics_summary,
            "action_intent_distribution": action_semantics_summary[
                "action_intent_distribution"
            ],
            "keeper_response_distribution": action_semantics_summary[
                "keeper_response_distribution"
            ],
            "scene_progression_distribution": action_semantics_summary[
                "scene_progression_distribution"
            ],
            "player_action_diversity_count": action_semantics_summary[
                "player_action_diversity_count"
            ],
            "scene_progression_count": action_semantics_summary[
                "scene_progression_count"
            ],
            "action_repetition_count": action_semantics_summary[
                "action_repetition_count"
            ],
            "action_diversity_score": action_semantics_summary[
                "action_diversity_score"
            ],
            "action_coherence_score": action_semantics_summary[
                "action_coherence_score"
            ],
            "variant_action_profile_match": action_semantics_summary[
                "variant_action_profile_match"
            ],
            "previous_turn_link_present": action_semantics_summary[
                "previous_turn_link_present"
            ],
            "has_action_semantics": action_semantics_summary["has_action_semantics"],
            "battle_log_summary": battle_log.to_payload(),
            "round_battle_logs": [row.to_payload() for row in battle_log.rounds],
            "battle_log_turns": [row.to_payload() for row in battle_log.turns],
            "battle_log_summary_present": battle_log.battle_log_summary_present,
            "round_next_hook_present": battle_log.round_next_hook_present,
            "investigation_continuity_ledger": continuity_ledger,
            "ledger_updates_by_round": ledger_updates,
            "ledger_context_included": bool(self.final_state.timeline_events),
            "ledger_public_safe": True,
            "ledger_item_counts": counts,
            "open_question_count": counts["open_question"],
            "possible_contradiction_count": counts["possible_contradiction"],
            "clue_thread_count": counts["clue_thread"],
            "npc_claim_memory": npc_claim_memory,
            "npc_claim_memory_version": npc_claim_memory["npc_claim_memory_version"],
            "named_npcs": npc_claim_memory["named_npcs"],
            "npc_claim_threads": npc_claim_memory["npc_claim_threads"],
            "npc_claim_updates_by_round": npc_claim_memory[
                "npc_claim_updates_by_round"
            ],
            "npc_claim_context_included": npc_claim_memory[
                "npc_claim_context_included"
            ],
            "npc_claim_memory_public_safe": True,
            "named_npc_count": npc_claim_memory["named_npc_count"],
            "npc_claim_count_total": npc_claim_memory["npc_claim_count_total"],
            "npc_claim_followup_count": npc_claim_memory["npc_claim_followup_count"],
            "npc_claim_possible_contradiction_count": npc_claim_memory[
                "npc_claim_possible_contradiction_count"
            ],
            "clue_graph_consistency": clue_graph,
            "clue_graph_version": clue_graph["clue_graph_version"],
            "clue_nodes": clue_graph["clue_nodes"],
            "clue_edges": clue_graph["clue_edges"],
            "clue_graph_updates_by_round": clue_graph[
                "clue_graph_updates_by_round"
            ],
            "clue_graph_context_included": clue_graph[
                "clue_graph_context_included"
            ],
            "clue_graph_public_safe": True,
            "clue_node_count": clue_graph["clue_node_count"],
            "clue_edge_count": clue_graph["clue_edge_count"],
            "npc_claim_support_edge_count": clue_graph[
                "npc_claim_support_edge_count"
            ],
            "npc_claim_challenge_edge_count": clue_graph[
                "npc_claim_challenge_edge_count"
            ],
            "open_question_clue_link_count": clue_graph[
                "open_question_clue_link_count"
            ],
            "orphan_clue_count": clue_graph["orphan_clue_count"],
            **highlights_payload,
        }


class AiSandboxProviderFullAutoLoopService:
    def __init__(
        self,
        *,
        scenario_policy: AiSandboxGeneratedScenarioPolicy | None = None,
        party_policy: AiSandboxGeneratedPartyPolicy | None = None,
        state_policy: AiSandboxSyntheticStatePolicy | None = None,
    ) -> None:
        self._scenario_policy = scenario_policy or AiSandboxGeneratedScenarioPolicy()
        self._party_policy = party_policy or AiSandboxGeneratedPartyPolicy()
        self._state_policy = state_policy or AiSandboxSyntheticStatePolicy()

    def run(
        self,
        loop_input: AiSandboxProviderFullAutoLoopInput,
    ) -> AiSandboxProviderFullAutoLoopResult:
        warnings = [
            *_input_warnings(loop_input),
            *_boundary_warnings(loop_input, self._scenario_policy, self._party_policy),
        ]
        if warnings:
            return self._safe_result(
                loop_input=loop_input,
                actor_inputs=(),
                actor_outputs=(),
                actor_call_order=(),
                provider_called_count=0,
                stop_reason=AiSandboxFullAutoStopReason.SAFETY_STOP,
                rounds_completed=0,
                warnings=tuple(warnings),
            )

        plan = loop_input.run_plan
        state = _initial_state(loop_input=loop_input, state_policy=self._state_policy)
        actor_inputs: list[AiSandboxProviderFullAutoActorInput] = []
        actor_outputs: list[AiSandboxProviderFullAutoSafeActorOutput] = []
        actor_call_order: list[str] = []
        provider_called_count = 0
        stop_reason = AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED
        rounds_completed = 0
        last_summary_by_actor: dict[str, str] = {}

        for round_index in range(1, plan.loop_policy.max_rounds + 1):
            round_stopped = False
            for actor in plan.actors_in_order:
                actor_input = _actor_input_for(
                    plan=plan,
                    scenario=loop_input.scenario_artifact,
                    party=loop_input.party_artifact,
                    state=state,
                    loop_metadata=loop_input.metadata or {},
                    actor_id=actor.actor_id,
                    role=actor.role,
                    actor_order=actor.order,
                    round_index=round_index,
                )
                actor_input_warnings = _scan_payload_for_warnings(
                    actor_input.to_payload(),
                    prefix=f"actor_input.{actor.actor_id}",
                )
                if actor_input_warnings:
                    warnings.extend(actor_input_warnings)
                    stop_reason = AiSandboxFullAutoStopReason.SAFETY_STOP
                    round_stopped = True
                    break

                actor_inputs.append(actor_input)
                actor_call_order.append(actor.actor_id)
                provider_called_count += 1
                turn_output = loop_input.provider_turn_port.run_actor_turn(actor_input)
                output_warnings = _turn_output_warnings(actor_input, turn_output)
                if not output_warnings and _is_repeated_action(
                    last_summary_by_actor,
                    turn_output,
                ):
                    output_warnings = ("repeated_action_loop",)
                    turn_output = AiSandboxProviderFullAutoTurnOutput.build(
                        actor_id=turn_output.actor_id,
                        role=turn_output.role,
                        round_index=turn_output.round_index,
                        status="repeated_action_loop",
                        safe_summary=turn_output.safe_summary,
                        metadata=turn_output.metadata or {},
                    )
                if output_warnings:
                    warnings.extend(output_warnings)
                    stop_reason = _stop_reason_for_turn_output(
                        turn_output,
                        output_warnings=output_warnings,
                    )
                    state = _state_with_turn_contract_diagnostics(
                        state=state,
                        turn_output=turn_output,
                        state_policy=self._state_policy,
                    )
                    round_stopped = True
                    break

                safe_output = _sanitize_turn_output(
                    actor_input,
                    turn_output,
                    prior_events=state.timeline_events,
                )
                actor_outputs.append(safe_output)
                last_summary_by_actor[actor.actor_id] = turn_output.safe_summary
                state = _append_safe_actor_output(
                    state=state,
                    actor_input=actor_input,
                    safe_output=safe_output,
                    scenario=loop_input.scenario_artifact,
                    plan=plan,
                    state_policy=self._state_policy,
                )
                explicit_stop = _explicit_stop_reason(safe_output)
                if explicit_stop is not None:
                    stop_reason = explicit_stop
                    round_stopped = True
                    break
            rounds_completed = round_index
            if round_stopped:
                break

        state = _with_state_stop_and_fingerprint(
            state=state,
            stop_reason=stop_reason,
            state_policy=self._state_policy,
        )
        validation = self._state_policy.validate_state(state)
        if not validation.is_valid:
            warnings.extend(
                f"synthetic_state_invalid:{violation.code.value}"
                for violation in validation.violations
            )
            stop_reason = AiSandboxFullAutoStopReason.SAFETY_STOP
            state = _with_state_stop_and_fingerprint(
                state=state,
                stop_reason=stop_reason,
                state_policy=self._state_policy,
            )
        observer_report = _observer_report_with_rule_metadata(
            self._state_policy.to_observer_report_snapshot(state),
            state,
        )
        run_history = _run_history_with_rule_metadata(
            self._state_policy.to_run_history_snapshot(state, observer_report),
            state,
        )
        return _result_with_fingerprint(
            AiSandboxProviderFullAutoLoopResult(
                run_id=state.run_id,
                final_state=state,
                observer_report=observer_report,
                run_history_snapshot=run_history,
                actor_inputs=tuple(actor_inputs),
                actor_outputs=tuple(actor_outputs),
                actor_call_order=tuple(actor_call_order),
                stop_reason=stop_reason,
                provider_called_count=provider_called_count,
                rounds_completed=rounds_completed,
                warnings=tuple(warnings),
                run_fingerprint="",
            )
        )

    def _safe_result(
        self,
        *,
        loop_input: AiSandboxProviderFullAutoLoopInput,
        actor_inputs: tuple[AiSandboxProviderFullAutoActorInput, ...],
        actor_outputs: tuple[AiSandboxProviderFullAutoSafeActorOutput, ...],
        actor_call_order: tuple[str, ...],
        provider_called_count: int,
        stop_reason: AiSandboxFullAutoStopReason,
        rounds_completed: int,
        warnings: tuple[str, ...],
    ) -> AiSandboxProviderFullAutoLoopResult:
        state = _initial_state(loop_input=loop_input, state_policy=self._state_policy)
        state = _with_state_stop_and_fingerprint(
            state=state,
            stop_reason=stop_reason,
            state_policy=self._state_policy,
        )
        observer_report = _observer_report_with_rule_metadata(
            self._state_policy.to_observer_report_snapshot(state),
            state,
        )
        run_history = _run_history_with_rule_metadata(
            self._state_policy.to_run_history_snapshot(state, observer_report),
            state,
        )
        return _result_with_fingerprint(
            AiSandboxProviderFullAutoLoopResult(
                run_id=state.run_id,
                final_state=state,
                observer_report=observer_report,
                run_history_snapshot=run_history,
                actor_inputs=actor_inputs,
                actor_outputs=actor_outputs,
                actor_call_order=actor_call_order,
                stop_reason=stop_reason,
                provider_called_count=provider_called_count,
                rounds_completed=rounds_completed,
                warnings=warnings,
                run_fingerprint="",
            )
        )


def _boundary_warnings(
    loop_input: AiSandboxProviderFullAutoLoopInput,
    scenario_policy: AiSandboxGeneratedScenarioPolicy,
    party_policy: AiSandboxGeneratedPartyPolicy,
) -> tuple[str, ...]:
    plan = loop_input.run_plan
    warnings: list[str] = []
    if not plan.validation.is_valid or not plan.can_start:
        warnings.append("invalid_run_plan")
    if plan.scenario_ref is None or plan.scenario_ref.scenario_id != loop_input.scenario_artifact.scenario_id:
        warnings.append("scenario_id_mismatch")
    if plan.party_ref is None or plan.party_ref.party_id != loop_input.party_artifact.party_id:
        warnings.append("party_id_mismatch")
    actors = tuple(plan.actors_in_order)
    keepers = [actor for actor in actors if actor.role == AiSandboxActorRole.KEEPER]
    players = [actor for actor in actors if actor.role == AiSandboxActorRole.PLAYER]
    if len(keepers) != 1:
        warnings.append("requires_exactly_one_kp")
    if len(players) < 2:
        warnings.append("requires_at_least_two_pl")
    if len(players) > 4:
        warnings.append("requires_at_most_four_pl")
    actor_ids = [actor.actor_id for actor in actors]
    if len(actor_ids) != len(set(actor_ids)):
        warnings.append("duplicate_actor_id")
    if scenario_policy.validate_artifact(loop_input.scenario_artifact).is_valid is False:
        warnings.append("invalid_scenario_artifact")
    if party_policy.validate_artifact(loop_input.party_artifact).is_valid is False:
        warnings.append("invalid_party_artifact")
    if loop_input.initial_state is not None:
        initial_validation = AiSandboxSyntheticStatePolicy().validate_state(
            loop_input.initial_state
        )
        if not initial_validation.is_valid:
            warnings.append("invalid_initial_synthetic_state")
    return tuple(dict.fromkeys(warnings))


def _input_warnings(
    loop_input: AiSandboxProviderFullAutoLoopInput,
) -> tuple[str, ...]:
    fields = [*_metadata_fields("metadata", loop_input.metadata or {})]
    warnings: list[str] = []
    for field, value in fields:
        warnings.extend(_marker_warnings(value, field))
    return tuple(warnings)


def _initial_state(
    *,
    loop_input: AiSandboxProviderFullAutoLoopInput,
    state_policy: AiSandboxSyntheticStatePolicy,
) -> AiSandboxSyntheticSandboxState:
    if loop_input.initial_state is not None:
        return _with_state_stop_and_fingerprint(
            state=loop_input.initial_state,
            stop_reason=loop_input.initial_state.stop_reason,
            state_policy=state_policy,
        )
    plan = loop_input.run_plan
    scenario = loop_input.scenario_artifact
    state = AiSandboxSyntheticSandboxState.build(
        sandbox_state_id=f"provider-full-auto-state-{plan.run_id}",
        run_id=plan.run_id or "unknown-run",
        scenario_id=scenario.scenario_id or "unknown-scenario",
        party_id=loop_input.party_artifact.party_id or "unknown-party",
        round_index=0,
        actor_states=tuple(
            AiSandboxSyntheticActorState.build(
                actor_id=actor.actor_id,
                role=actor.role,
                display_name=actor.display_name,
                current_location_id=_first_location_id(scenario),
                public_state_fingerprint=actor.public_profile_fingerprint,
                private_state_fingerprint=actor.private_profile_fingerprint,
                synthetic_memory_fingerprint=_provider_loop_fingerprint(
                    "initial-memory",
                    plan.run_id,
                    actor.actor_id,
                ),
                last_action_fingerprint=None,
                metadata={"source": "provider_full_auto_loop_scaffold"},
            )
            for actor in plan.actors_in_order
        ),
        clue_exposures=_initial_clue_exposures(
            scenario=scenario,
            actor_ids=tuple(actor.actor_id for actor in plan.actors_in_order),
        ),
        timeline_events=(),
        memory_entries=(),
        proposed_consequences=(),
        metadata={"source": "provider_full_auto_loop_scaffold"},
        not_authoritative=True,
        canonical_state_mutated=False,
    )
    return _with_state_stop_and_fingerprint(
        state=state,
        stop_reason=None,
        state_policy=state_policy,
    )


def _actor_input_for(
    *,
    plan: AiSandboxFullAutoRunPlan,
    scenario: AiSandboxGeneratedScenarioArtifact,
    party: AiSandboxGeneratedPartyArtifact,
    state: AiSandboxSyntheticSandboxState,
    loop_metadata: Mapping[str, str],
    actor_id: str,
    role: AiSandboxActorRole,
    actor_order: int,
    round_index: int,
) -> AiSandboxProviderFullAutoActorInput:
    private_context_fingerprint = _private_context_for(party, actor_id, role)
    scenario_metadata = dict(getattr(scenario, "metadata", {}) or {})
    party_metadata = dict(getattr(party, "metadata", {}) or {})
    variant = (
        loop_metadata.get("variant")
        or scenario_metadata.get("variant")
        or party_metadata.get("variant")
        or "fog-hotel"
    )
    seed = (
        loop_metadata.get("seed")
        or scenario_metadata.get("seed")
        or party_metadata.get("seed")
        or ""
    )
    continuity_ledger = build_investigation_continuity_ledger(
        state.timeline_events,
        variant=str(variant),
    )
    npc_claim_memory = build_npc_claim_memory(
        state.timeline_events,
        continuity_ledger=continuity_ledger,
        variant=str(variant),
        scenario_npcs=scenario.npc_refs,
    )
    metadata: dict[str, str] = {
        "source": "provider_full_auto_loop_scaffold",
        "context_mode": "fingerprints_only",
        "public_premise_fingerprint": scenario.public_premise_fingerprint,
        "party_public_summary_fingerprint": party.party_public_summary_fingerprint,
        "context_included": "false",
        "provider_body_persisted": "false",
        "variant": str(variant),
        "seed": str(seed),
        **_round_strategy_metadata(
            variant=str(variant),
            round_index=round_index,
            actor_id=actor_id,
            role=role,
            actor_order=actor_order,
            timeline_events=state.timeline_events,
        ),
        **build_compact_ledger_prompt_context(
            state.timeline_events,
            variant=str(variant),
            max_bullets=5,
        ),
        **build_compact_npc_claim_prompt_context(
            state.timeline_events,
            continuity_ledger=continuity_ledger,
            variant=str(variant),
            scenario_npcs=scenario.npc_refs,
            max_bullets=4,
        ),
        **build_compact_clue_graph_prompt_context(
            state.timeline_events,
            continuity_ledger=continuity_ledger,
            npc_claim_memory=npc_claim_memory,
            variant=str(variant),
            max_bullets=5,
        ),
    }
    if role == AiSandboxActorRole.KEEPER:
        metadata["visibility_scope"] = "kp_only_fingerprints"
        metadata["kp_only_truth_fingerprint"] = scenario.kp_only_truth_fingerprint
    else:
        metadata["visibility_scope"] = "actor_private_fingerprints"
        metadata["shared_discoveries_fingerprint"] = _provider_loop_fingerprint(
            "shared-discoveries",
            state.state_fingerprint,
            actor_id,
        )
    return AiSandboxProviderFullAutoActorInput.build(
        run_id=plan.run_id,
        actor_id=actor_id,
        role=role,
        actor_order=actor_order,
        round_index=round_index,
        scenario_id=scenario.scenario_id,
        party_id=party.party_id,
        context_fingerprint=_provider_loop_fingerprint(
            "actor-context",
            plan.run_id,
            round_index,
            actor_id,
            role.value,
            state.state_fingerprint,
            private_context_fingerprint or "",
        ),
        visible_context_summary_fingerprint=_provider_loop_fingerprint(
            "visible-summary",
            plan.run_id,
            round_index,
            actor_id,
            scenario.public_premise_fingerprint,
            party.party_public_summary_fingerprint,
        ),
        private_context_fingerprint=private_context_fingerprint,
        synthetic_state_fingerprint=state.state_fingerprint,
        metadata=metadata,
    )


def _round_strategy_metadata(
    *,
    variant: str,
    round_index: int,
    actor_id: str,
    role: AiSandboxActorRole,
    actor_order: int,
    timeline_events: Sequence[AiSandboxSyntheticTimelineEvent],
) -> Mapping[str, str]:
    previous = _previous_actor_event_metadata(timeline_events, actor_id)
    options = _phase_action_options(
        variant=variant,
        round_index=round_index,
        role=role,
    )
    preferred_action = ""
    preferred_keeper = ""
    if role == AiSandboxActorRole.KEEPER:
        previous_keeper = str(previous.get("keeper_response_type") or "")
        keeper_options = [item for item in options if item != previous_keeper] or list(options)
        preferred_keeper = keeper_options[0] if keeper_options else ""
    else:
        previous_action = str(previous.get("action_intent") or "")
        player_options = [item for item in options if item != previous_action] or list(options)
        if player_options:
            preferred_action = player_options[(max(actor_order, 1) - 1) % len(player_options)]
    previous_action = str(previous.get("action_intent") or "")
    previous_keeper_response = str(previous.get("keeper_response_type") or "")
    previous_scene = str(previous.get("scene_progression_tag") or "")
    previous_summary_fingerprint = str(previous.get("summary_fingerprint") or "")
    return {
        "round_strategy_hint": _round_strategy_hint(variant, round_index),
        "anti_repetition_hint_applied": "true",
        "previous_action_context_included": "true",
        "next_hook_context_included": "true",
        "phase_aware_action_options": "true",
        "phase_aware_action_option_list": ",".join(options),
        "phase_aware_keeper_response_options": ",".join(
            _phase_action_options(
                variant=variant,
                round_index=round_index,
                role=AiSandboxActorRole.KEEPER,
            )
        ),
        "preferred_action_intent": preferred_action,
        "preferred_keeper_response_type": preferred_keeper,
        "previous_actor_action_intent": previous_action,
        "previous_keeper_response_type": previous_keeper_response,
        "previous_actor_scene_progression_tag": previous_scene,
        "previous_action_context": (
            "none"
            if not previous
            else (
                f"previous_action={previous_action or previous_keeper_response}; "
                f"previous_scene={previous_scene}; "
                f"previous_summary_fingerprint={previous_summary_fingerprint}"
            )
        ),
        "next_hook_context": _next_hook_hint(variant, round_index),
    }


def _previous_actor_event_metadata(
    timeline_events: Sequence[AiSandboxSyntheticTimelineEvent],
    actor_id: str,
) -> Mapping[str, str]:
    for event in reversed(timeline_events):
        if event.actor_id == actor_id:
            metadata = dict(event.metadata or {})
            metadata["summary_fingerprint"] = event.summary_fingerprint
            return metadata
    return {}


def _phase_action_options(
    *,
    variant: str,
    round_index: int,
    role: AiSandboxActorRole,
) -> tuple[str, ...]:
    normalized = str(variant or "fog-hotel").strip().casefold()
    phase_index = max(0, min(int(round_index) - 1, 2))
    if role == AiSandboxActorRole.KEEPER:
        options = {
            "fog-hotel": (
                ("frame_scene", "reveal_clue"),
                ("raise_pressure", "answer_question", "reveal_clue"),
                ("answer_question", "close_round", "raise_pressure"),
            ),
            "locked-museum": (
                ("frame_scene", "reveal_clue"),
                ("reveal_clue", "answer_question", "raise_pressure"),
                ("answer_question", "close_round", "reveal_clue"),
            ),
            "midnight-train": (
                ("frame_scene", "raise_pressure"),
                ("raise_pressure", "reveal_clue", "answer_question"),
                ("close_round", "raise_pressure", "answer_question"),
            ),
        }
    else:
        options = {
            "fog-hotel": (
                ("ask_npc", "inspect_scene"),
                ("press_for_truth", "cross_check_clue", "inspect_scene"),
                ("cross_check_clue", "ask_npc", "press_for_truth"),
            ),
            "locked-museum": (
                ("inspect_object", "research_archive"),
                ("cross_check_clue", "test_hypothesis", "research_archive"),
                ("test_hypothesis", "cross_check_clue", "inspect_object"),
            ),
            "midnight-train": (
                ("move_to_location", "ask_npc"),
                ("avoid_danger", "press_for_truth", "ask_npc"),
                ("press_for_truth", "avoid_danger", "move_to_location"),
            ),
        }
    return options.get(normalized, options["fog-hotel"])[phase_index]


def _round_strategy_hint(variant: str, round_index: int) -> str:
    normalized = str(variant or "fog-hotel").strip().casefold()
    phase = max(1, min(int(round_index), 3))
    hints = {
        "fog-hotel": (
            "slow-burn witness setup; collect testimony before pressure",
            "compare testimony with room evidence; escalate SAN pressure carefully",
            "connect ledger contradictions to missing guest and hand off for review",
        ),
        "locked-museum": (
            "establish exhibit object and archive/security evidence",
            "cross-check archive record, security log, and hidden mechanism",
            "test evidence-chain hypothesis and prepare keeper adjudication",
        ),
        "midnight-train": (
            "establish carriage movement, conductor/ticket clue, and deadline",
            "push passenger pressure and risky movement between cars",
            "resolve timetable pressure with chase/danger handoff",
        ),
    }
    return hints.get(normalized, hints["fog-hotel"])[phase - 1]


def _next_hook_hint(variant: str, round_index: int) -> str:
    normalized = str(variant or "fog-hotel").strip().casefold()
    phase = max(1, min(int(round_index), 3))
    hooks = {
        "fog-hotel": (
            "next: question a witness without repeating the arrival beat",
            "next: compare ledger and room evidence instead of another generic search",
            "next: summarize contradiction and request human review for handoff",
        ),
        "locked-museum": (
            "next: move from exhibit label to archive/security evidence",
            "next: test the hidden mechanism against the evidence chain",
            "next: close with public-safe artifact conclusion",
        ),
        "midnight-train": (
            "next: change carriage or pressure a passenger before midnight",
            "next: turn risky movement into a clue/danger decision",
            "next: close the timetable pressure for human review",
        ),
    }
    return hooks.get(normalized, hooks["fog-hotel"])[phase - 1]


def _append_safe_actor_output(
    *,
    state: AiSandboxSyntheticSandboxState,
    actor_input: AiSandboxProviderFullAutoActorInput,
    safe_output: AiSandboxProviderFullAutoSafeActorOutput,
    scenario: AiSandboxGeneratedScenarioArtifact,
    plan: AiSandboxFullAutoRunPlan,
    state_policy: AiSandboxSyntheticStatePolicy,
) -> AiSandboxSyntheticSandboxState:
    event_id = _event_id(
        run_id=state.run_id,
        round_index=actor_input.round_index,
        actor_id=actor_input.actor_id,
    )
    rule_event_metadata = _rule_event_metadata(safe_output)
    event_clue_ids = _csv_metadata(rule_event_metadata.get("discovered_clue_refs")) + _csv_metadata(
        rule_event_metadata.get("uncertain_clue_refs")
    )
    event = AiSandboxSyntheticTimelineEvent.build(
        event_id=event_id,
        round_index=actor_input.round_index,
        actor_id=actor_input.actor_id,
        event_kind=safe_output.event_kind,
        visibility=_visibility_for(actor_input.role),
        summary_fingerprint=safe_output.safe_summary_fingerprint,
        proposed_event_fingerprint=safe_output.proposed_event_fingerprint,
        affected_actor_ids=_affected_actor_ids(plan, actor_input.actor_id),
        clue_ids=event_clue_ids,
        stop_reason=safe_output.stop_reason,
        metadata={
            "source": "provider_full_auto_loop_scaffold",
            "validation_fingerprint": safe_output.validation_fingerprint,
            **rule_event_metadata,
        },
        not_authoritative=True,
        canonical_state_mutated=False,
    )
    memory = AiSandboxSyntheticMemoryEntry.build(
        memory_id=f"memory-{event_id}",
        actor_id=actor_input.actor_id,
        round_index=actor_input.round_index,
        visibility=event.visibility,
        summary_fingerprint=safe_output.safe_summary_fingerprint,
        source_event_ids=(event_id,),
        metadata={"source": "provider_full_auto_loop_scaffold", **rule_event_metadata},
        not_authoritative=True,
    )
    consequence = AiSandboxProposedConsequence.build(
        consequence_id=f"consequence-{event_id}",
        source_event_id=event_id,
        summary_fingerprint=_provider_loop_fingerprint(
            "consequence",
            event_id,
            safe_output.proposed_event_fingerprint,
        ),
        risk_level="review_required",
        requires_review_for_handoff=True,
        metadata={"source": "provider_full_auto_loop_scaffold", **rule_event_metadata},
        not_authoritative=True,
    )
    clue_exposures = _updated_clue_exposures_for_rule_cues(
        clue_exposures=state.clue_exposures,
        actor_ids=tuple(actor.actor_id for actor in state.actor_states),
        round_index=actor_input.round_index,
        event_id=event_id,
        discovered_clue_refs=_csv_metadata(rule_event_metadata.get("discovered_clue_refs")),
        uncertain_clue_refs=_csv_metadata(rule_event_metadata.get("uncertain_clue_refs")),
    )
    state_metadata = _state_metadata_with_rule_cues(
        state=state,
        scenario=scenario,
        event_metadata=rule_event_metadata,
    )
    updated_state = AiSandboxSyntheticSandboxState.build(
        sandbox_state_id=state.sandbox_state_id,
        run_id=state.run_id,
        scenario_id=state.scenario_id,
        party_id=state.party_id,
        round_index=actor_input.round_index,
        actor_states=_updated_actor_states(
            actor_states=state.actor_states,
            actor_id=actor_input.actor_id,
            last_action_fingerprint=safe_output.proposed_event_fingerprint,
            round_index=actor_input.round_index,
        ),
        clue_exposures=clue_exposures,
        timeline_events=(*state.timeline_events, event),
        memory_entries=(*state.memory_entries, memory),
        proposed_consequences=(*state.proposed_consequences, consequence),
        stop_reason=state.stop_reason,
        metadata=state_metadata,
        not_authoritative=True,
        canonical_state_mutated=False,
    )
    return _with_state_stop_and_fingerprint(
        state=updated_state,
        stop_reason=state.stop_reason,
        state_policy=state_policy,
    )


def _sanitize_turn_output(
    actor_input: AiSandboxProviderFullAutoActorInput,
    turn_output: AiSandboxProviderFullAutoTurnOutput,
    *,
    prior_events: Sequence[AiSandboxSyntheticTimelineEvent] = (),
) -> AiSandboxProviderFullAutoSafeActorOutput:
    rule_cues = build_rule_cues_from_metadata(
        metadata=turn_output.metadata or {},
        actor_id=actor_input.actor_id,
        round_index=actor_input.round_index,
    )
    rule_stop_reason = stop_reason_for_rule_cues(rule_cues)
    stop_reason = turn_output.stop_reason or rule_stop_reason
    summary_fingerprint = _provider_loop_fingerprint(
        "safe-summary",
        actor_input.run_id,
        actor_input.round_index,
        actor_input.actor_id,
        turn_output.safe_summary,
    )
    proposed_event_fingerprint = _provider_loop_fingerprint(
        "proposal",
        actor_input.run_id,
        actor_input.round_index,
        actor_input.actor_id,
        turn_output.safe_summary,
        turn_output.status,
    )
    turn_metadata = dict(turn_output.metadata or {})
    actor_metadata = dict(actor_input.metadata or {})
    semantics = build_turn_action_semantics(
        actor_id=actor_input.actor_id,
        actor_role=actor_input.role.value,
        actor_order=actor_input.actor_order,
        round_index=actor_input.round_index,
        variant=turn_metadata.get("variant") or actor_metadata.get("variant") or "fog-hotel",
        prior_events=prior_events,
    )
    return AiSandboxProviderFullAutoSafeActorOutput(
        actor_id=actor_input.actor_id,
        role=actor_input.role,
        round_index=actor_input.round_index,
        status=turn_output.status,
        event_kind=_event_kind_for_rule_cues(
            rule_cues,
            turn_output.event_kind or _event_kind_for(actor_input.role, stop_reason),
        ),
        safe_summary_fingerprint=summary_fingerprint,
        proposed_event_fingerprint=proposed_event_fingerprint,
        validation_fingerprint=_provider_loop_fingerprint(
            "validation",
            actor_input.run_id,
            actor_input.round_index,
            actor_input.actor_id,
            summary_fingerprint,
        ),
        stop_reason=stop_reason,
        metadata={
            "source": "provider_full_auto_loop_sanitizer",
            **turn_action_semantics_metadata(semantics),
            **_turn_contract_event_metadata(turn_metadata),
            **rule_cue_metadata(rule_cues),
        },
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _turn_output_warnings(
    actor_input: AiSandboxProviderFullAutoActorInput,
    turn_output: AiSandboxProviderFullAutoTurnOutput,
) -> tuple[str, ...]:
    warnings: list[str] = []
    if turn_output.actor_id != actor_input.actor_id:
        warnings.append("actor_output_id_mismatch")
    if turn_output.role != actor_input.role:
        warnings.append("actor_output_role_mismatch")
    if turn_output.round_index != actor_input.round_index:
        warnings.append("actor_output_round_mismatch")
    if not turn_output.not_authoritative or turn_output.canonical_state_mutated:
        warnings.append("actor_output_authority_flags_rejected")
    if turn_output.status != "ok":
        warnings.append(f"actor_output_status:{turn_output.status}")
    if not turn_output.safe_summary:
        warnings.append("invalid_output")
    warnings.extend(
        _scan_payload_for_warnings(
            turn_output.to_payload(),
            prefix=f"actor_output.{turn_output.actor_id}",
        )
    )
    return tuple(warnings)


def _stop_reason_for_turn_output(
    turn_output: AiSandboxProviderFullAutoTurnOutput,
    *,
    output_warnings: Sequence[str] = (),
) -> AiSandboxFullAutoStopReason:
    if turn_output.stop_reason is not None:
        return turn_output.stop_reason
    if "invalid_output" in output_warnings:
        return AiSandboxFullAutoStopReason.INVALID_JSON
    return _status_to_stop_reason(turn_output.status)


def _explicit_stop_reason(
    output: AiSandboxProviderFullAutoSafeActorOutput,
) -> AiSandboxFullAutoStopReason | None:
    if output.stop_reason is not None:
        return output.stop_reason
    if output.status != "ok":
        return _status_to_stop_reason(output.status)
    return None


def _status_to_stop_reason(status: str) -> AiSandboxFullAutoStopReason:
    return {
        "provider_error": AiSandboxFullAutoStopReason.PROVIDER_ERROR,
        "endpoint_unavailable": AiSandboxFullAutoStopReason.PROVIDER_ERROR,
        "timeout": AiSandboxFullAutoStopReason.TIMEOUT,
        "invalid_json": AiSandboxFullAutoStopReason.INVALID_JSON,
        "invalid_output": AiSandboxFullAutoStopReason.INVALID_JSON,
        "turn_json_parse_failed": AiSandboxFullAutoStopReason.INVALID_JSON,
        "turn_json_empty_output": AiSandboxFullAutoStopReason.INVALID_JSON,
        "turn_json_missing_required_field": AiSandboxFullAutoStopReason.INVALID_JSON,
        "turn_json_wrong_type": AiSandboxFullAutoStopReason.INVALID_JSON,
        "turn_json_invalid_enum": AiSandboxFullAutoStopReason.INVALID_JSON,
        "turn_json_repair_failed": AiSandboxFullAutoStopReason.INVALID_JSON,
        "turn_json_unsafe_marker": AiSandboxFullAutoStopReason.SAFETY_STOP,
        "collector_mismatch": AiSandboxFullAutoStopReason.COLLECTOR_MISMATCH,
        "safety_stop": AiSandboxFullAutoStopReason.SAFETY_STOP,
        "secret_boundary_violation": AiSandboxFullAutoStopReason.SECRET_BOUNDARY_VIOLATION,
        "visibility_violation": AiSandboxFullAutoStopReason.VISIBILITY_VIOLATION,
        "repeated_action_loop": AiSandboxFullAutoStopReason.REPEATED_ACTION_LOOP,
        "combat_or_san_required": AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED,
        "san_check_suggested": AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED,
        "combat_or_chase_possible": AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED,
        "dice_required": AiSandboxFullAutoStopReason.DICE_REQUIRED,
        "keeper_adjudication_needed": AiSandboxFullAutoStopReason.MANUAL_REVIEW_REQUIRED,
        "user_pause": AiSandboxFullAutoStopReason.USER_PAUSE,
    }.get(status, AiSandboxFullAutoStopReason.SAFETY_STOP)


def _event_kind_for(
    role: AiSandboxActorRole,
    stop_reason: AiSandboxFullAutoStopReason | None,
) -> AiSandboxSyntheticEventKind:
    if stop_reason == AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED:
        return AiSandboxSyntheticEventKind.COMBAT_OR_SAN_TRIGGER
    if stop_reason == AiSandboxFullAutoStopReason.DICE_REQUIRED:
        return AiSandboxSyntheticEventKind.RULES_REQUIRED
    if stop_reason == AiSandboxFullAutoStopReason.USER_PAUSE:
        return AiSandboxSyntheticEventKind.USER_PAUSE
    if stop_reason is not None:
        return AiSandboxSyntheticEventKind.SYSTEM_STOP
    return (
        AiSandboxSyntheticEventKind.KP_NARRATION
        if role == AiSandboxActorRole.KEEPER
        else AiSandboxSyntheticEventKind.PLAYER_INTENT
    )


def _event_kind_for_rule_cues(
    rule_cues: Sequence[AiSandboxCocRuleCue],
    fallback: AiSandboxSyntheticEventKind,
) -> AiSandboxSyntheticEventKind:
    cue_types = {cue.cue_type for cue in rule_cues}
    if (
        AiSandboxCocRuleCueType.COMBAT_OR_CHASE_POSSIBLE in cue_types
        or AiSandboxCocRuleCueType.SAN_CHECK_SUGGESTED in cue_types
    ):
        return AiSandboxSyntheticEventKind.COMBAT_OR_SAN_TRIGGER
    if (
        AiSandboxCocRuleCueType.DICE_REQUIRED in cue_types
        or AiSandboxCocRuleCueType.KEEPER_ADJUDICATION_NEEDED in cue_types
    ):
        return AiSandboxSyntheticEventKind.RULES_REQUIRED
    if AiSandboxCocRuleCueType.CLUE_DISCOVERED in cue_types:
        return AiSandboxSyntheticEventKind.CLUE_EXPOSURE
    if AiSandboxCocRuleCueType.NPC_REACTION_SHIFT in cue_types:
        return AiSandboxSyntheticEventKind.NPC_INTERACTION
    return fallback


def _rule_event_metadata(
    safe_output: AiSandboxProviderFullAutoSafeActorOutput,
) -> Mapping[str, str]:
    metadata = dict(safe_output.metadata or {})
    return {
        key: value
        for key, value in metadata.items()
        if key
        in ACTION_SEMANTIC_METADATA_KEYS
        | set(PROMPT_CONTEXT_METADATA_KEYS)
        | {
            "turn_contract_stage",
            "turn_contract_error_code",
            "turn_contract_missing_fields",
            "turn_contract_wrong_type_fields",
            "turn_contract_invalid_enum_fields",
            "turn_contract_repair_actions",
            "turn_contract_repair_attempted",
            "turn_contract_repair_success",
            "turn_contract_actor_id",
            "turn_contract_actor_role",
            "raw_provider_body_persisted",
            "rule_cue_count",
            "rule_cue_types",
            "rule_cue_fingerprint",
            "discovered_clue_refs",
            "uncertain_clue_refs",
            "stop_reason_from_rule_cue",
        }
    }


def _state_metadata_with_rule_cues(
    *,
    state: AiSandboxSyntheticSandboxState,
    scenario: AiSandboxGeneratedScenarioArtifact,
    event_metadata: Mapping[str, str],
) -> Mapping[str, str]:
    discovered = _merge_csv(
        state.metadata.get("discovered_clue_refs") if state.metadata else "",
        event_metadata.get("discovered_clue_refs"),
    )
    uncertain = _merge_csv(
        state.metadata.get("uncertain_clue_refs") if state.metadata else "",
        event_metadata.get("uncertain_clue_refs"),
    )
    cue_types = _merge_csv(
        state.metadata.get("rule_cue_types") if state.metadata else "",
        event_metadata.get("rule_cue_types"),
    )
    core_refs = (
        tuple(scenario.clue_graph_ref.required_core_clue_ids)
        if scenario.clue_graph_ref is not None
        else ()
    )
    summary = AiSandboxCocRuleCueSummary.build(
        cues=(),
        discovered_clue_refs=discovered,
        uncertain_clue_refs=uncertain,
        core_clue_refs=core_refs,
    )
    prior_count = int((state.metadata or {}).get("rule_cue_count", "0") or 0)
    event_count = int(event_metadata.get("rule_cue_count", "0") or 0)
    metadata = {
        **dict(state.metadata or {}),
        "rule_cue_count": str(prior_count + event_count),
        "rule_cue_types": ",".join(cue_types),
        "discovered_clue_refs": ",".join(discovered),
        "uncertain_clue_refs": ",".join(uncertain),
        "remaining_core_clue_count": str(
            summary.clue_progression.remaining_core_clue_count
        ),
        "clue_progression_fingerprint": stable_fingerprint(
            summary.clue_progression.to_payload()
        ),
    }
    metadata.update(_state_prompt_context_metadata(event_metadata))
    if event_metadata.get("rule_cue_fingerprint"):
        metadata["latest_rule_cue_fingerprint"] = event_metadata["rule_cue_fingerprint"]
    if event_metadata.get("stop_reason_from_rule_cue"):
        metadata["stop_reason_from_rule_cue"] = event_metadata["stop_reason_from_rule_cue"]
    return metadata


def _turn_contract_event_metadata(metadata: Mapping[str, Any]) -> Mapping[str, str]:
    safe = {
        str(key): str(value)
        for key, value in metadata.items()
        if str(key) in ACTION_SEMANTIC_METADATA_KEYS
        or str(key).startswith("turn_contract_")
    }
    if "raw_provider_body_persisted" in metadata:
        safe["raw_provider_body_persisted"] = "false"
    return safe


def _state_with_turn_contract_diagnostics(
    *,
    state: AiSandboxSyntheticSandboxState,
    turn_output: AiSandboxProviderFullAutoTurnOutput,
    state_policy: AiSandboxSyntheticStatePolicy,
) -> AiSandboxSyntheticSandboxState:
    turn_metadata = _turn_contract_event_metadata(turn_output.metadata or {})
    if not turn_metadata:
        return state
    updated = AiSandboxSyntheticSandboxState.build(
        sandbox_state_id=state.sandbox_state_id,
        run_id=state.run_id,
        scenario_id=state.scenario_id,
        party_id=state.party_id,
        round_index=state.round_index,
        actor_states=state.actor_states,
        clue_exposures=state.clue_exposures,
        timeline_events=state.timeline_events,
        memory_entries=state.memory_entries,
        proposed_consequences=state.proposed_consequences,
        stop_reason=state.stop_reason,
        metadata={
            **dict(state.metadata or {}),
            **turn_metadata,
            "latest_turn_status": turn_output.status,
        },
        not_authoritative=True,
        canonical_state_mutated=False,
    )
    return _with_state_stop_and_fingerprint(
        state=updated,
        stop_reason=state.stop_reason,
        state_policy=state_policy,
    )


def _updated_clue_exposures_for_rule_cues(
    *,
    clue_exposures: tuple[AiSandboxSyntheticClueExposure, ...],
    actor_ids: tuple[str, ...],
    round_index: int,
    event_id: str,
    discovered_clue_refs: tuple[str, ...],
    uncertain_clue_refs: tuple[str, ...],
) -> tuple[AiSandboxSyntheticClueExposure, ...]:
    discovered = set(discovered_clue_refs)
    uncertain = set(uncertain_clue_refs)
    if not discovered and not uncertain:
        return clue_exposures
    updated: list[AiSandboxSyntheticClueExposure] = []
    for exposure in clue_exposures:
        metadata = dict(exposure.metadata or {})
        if exposure.clue_id in discovered:
            metadata.update(
                {
                    "rule_cue": "clue_discovered",
                    "source": "provider_full_auto_loop_rule_cue",
                }
            )
            updated.append(
                AiSandboxSyntheticClueExposure.build(
                    clue_id=exposure.clue_id,
                    exposure_state=AiSandboxSyntheticClueExposureState.SHARED_DISCOVERY,
                    visibility=AiSandboxSyntheticVisibility.SHARED_DISCOVERY,
                    visible_to_actor_ids=actor_ids,
                    exposed_round_index=round_index,
                    exposure_event_id=event_id,
                    public_text_fingerprint=exposure.public_text_fingerprint,
                    kp_only_truth_fingerprint=exposure.kp_only_truth_fingerprint,
                    metadata=metadata,
                )
            )
            continue
        if exposure.clue_id in uncertain:
            metadata.update(
                {
                    "rule_cue": "clue_missed_or_uncertain",
                    "source": "provider_full_auto_loop_rule_cue",
                }
            )
        updated.append(
            AiSandboxSyntheticClueExposure.build(
                clue_id=exposure.clue_id,
                exposure_state=exposure.exposure_state,
                visibility=exposure.visibility,
                visible_to_actor_ids=exposure.visible_to_actor_ids,
                exposed_round_index=exposure.exposed_round_index,
                exposure_event_id=exposure.exposure_event_id,
                public_text_fingerprint=exposure.public_text_fingerprint,
                kp_only_truth_fingerprint=exposure.kp_only_truth_fingerprint,
                metadata=metadata,
            )
        )
    return tuple(updated)


def _initial_clue_exposures(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact,
    actor_ids: tuple[str, ...],
) -> tuple[AiSandboxSyntheticClueExposure, ...]:
    keeper_ids = _keeper_ids(actor_ids)
    exposures: list[AiSandboxSyntheticClueExposure] = []
    for clue in (*scenario.clue_refs, *scenario.red_herring_refs):
        is_public = clue.visibility in {
            AiSandboxScenarioVisibility.PUBLIC,
            AiSandboxScenarioVisibility.SHARED_DISCOVERY,
        }
        exposures.append(
            AiSandboxSyntheticClueExposure.build(
                clue_id=clue.clue_id,
                exposure_state=(
                    AiSandboxSyntheticClueExposureState.SHARED_DISCOVERY
                    if is_public
                    else AiSandboxSyntheticClueExposureState.HIDDEN
                ),
                visibility=(
                    AiSandboxSyntheticVisibility.SHARED_DISCOVERY
                    if is_public
                    else AiSandboxSyntheticVisibility.HIDDEN
                ),
                visible_to_actor_ids=actor_ids if is_public else keeper_ids,
                exposed_round_index=0 if is_public else None,
                public_text_fingerprint=clue.public_text_fingerprint,
                kp_only_truth_fingerprint=clue.kp_only_truth_fingerprint,
                metadata={"source": "provider_full_auto_loop_scaffold"},
            )
        )
    return tuple(exposures)


def _updated_actor_states(
    *,
    actor_states: tuple[AiSandboxSyntheticActorState, ...],
    actor_id: str,
    last_action_fingerprint: str,
    round_index: int,
) -> tuple[AiSandboxSyntheticActorState, ...]:
    return tuple(
        AiSandboxSyntheticActorState.build(
            actor_id=actor.actor_id,
            role=actor.role,
            display_name=actor.display_name,
            current_location_id=actor.current_location_id,
            public_state_fingerprint=actor.public_state_fingerprint,
            private_state_fingerprint=actor.private_state_fingerprint,
            synthetic_memory_fingerprint=_provider_loop_fingerprint(
                "synthetic-memory",
                actor.actor_id,
                round_index,
                last_action_fingerprint
                if actor.actor_id == actor_id
                else actor.synthetic_memory_fingerprint,
            ),
            last_action_fingerprint=(
                last_action_fingerprint
                if actor.actor_id == actor_id
                else actor.last_action_fingerprint
            ),
            metadata=actor.metadata or {},
        )
        for actor in actor_states
    )


def _with_state_stop_and_fingerprint(
    *,
    state: AiSandboxSyntheticSandboxState,
    stop_reason: AiSandboxFullAutoStopReason | None,
    state_policy: AiSandboxSyntheticStatePolicy,
) -> AiSandboxSyntheticSandboxState:
    next_state = AiSandboxSyntheticSandboxState.build(
        sandbox_state_id=state.sandbox_state_id,
        run_id=state.run_id,
        scenario_id=state.scenario_id,
        party_id=state.party_id,
        round_index=state.round_index,
        actor_states=state.actor_states,
        clue_exposures=state.clue_exposures,
        timeline_events=state.timeline_events,
        memory_entries=state.memory_entries,
        proposed_consequences=state.proposed_consequences,
        stop_reason=stop_reason,
        metadata=state.metadata or {},
        not_authoritative=True,
        canonical_state_mutated=False,
    )
    return AiSandboxSyntheticSandboxState.build(
        sandbox_state_id=next_state.sandbox_state_id,
        run_id=next_state.run_id,
        scenario_id=next_state.scenario_id,
        party_id=next_state.party_id,
        round_index=next_state.round_index,
        actor_states=next_state.actor_states,
        clue_exposures=next_state.clue_exposures,
        timeline_events=next_state.timeline_events,
        memory_entries=next_state.memory_entries,
        proposed_consequences=next_state.proposed_consequences,
        stop_reason=next_state.stop_reason,
        state_fingerprint=state_policy.compute_state_fingerprint(next_state),
        metadata=next_state.metadata or {},
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _private_context_for(
    party: AiSandboxGeneratedPartyArtifact,
    actor_id: str,
    role: AiSandboxActorRole,
) -> str | None:
    if role == AiSandboxActorRole.KEEPER:
        return party.kp_profile.kp_only_style_fingerprint if party.kp_profile else None
    for investigator in party.investigator_profiles:
        if investigator.actor_id == actor_id:
            return investigator.private_background_fingerprint
    return None


def _affected_actor_ids(
    plan: AiSandboxFullAutoRunPlan,
    current_actor_id: str,
) -> tuple[str, ...]:
    return tuple(
        actor.actor_id
        for actor in plan.actors_in_order
        if actor.actor_id != current_actor_id and actor.role == AiSandboxActorRole.PLAYER
    )


def _visibility_for(role: AiSandboxActorRole) -> AiSandboxSyntheticVisibility:
    return (
        AiSandboxSyntheticVisibility.KP_ONLY
        if role == AiSandboxActorRole.KEEPER
        else AiSandboxSyntheticVisibility.ACTOR_PRIVATE
    )


def _event_id(*, run_id: str, round_index: int, actor_id: str) -> str:
    safe_actor_id = actor_id.replace("_", "-")
    return f"{run_id}-provider-full-auto-round-{round_index}-{safe_actor_id}"


def _first_location_id(scenario: AiSandboxGeneratedScenarioArtifact) -> str | None:
    return scenario.location_refs[0].location_id if scenario.location_refs else None


def _keeper_ids(actor_ids: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(actor_id for actor_id in actor_ids if actor_id == "keeper") or actor_ids[:1]


def _is_repeated_action(
    last_summary_by_actor: Mapping[str, str],
    turn_output: AiSandboxProviderFullAutoTurnOutput,
) -> bool:
    return (
        turn_output.status == "ok"
        and bool(turn_output.safe_summary)
        and last_summary_by_actor.get(turn_output.actor_id) == turn_output.safe_summary
    )


def _result_with_fingerprint(
    result: AiSandboxProviderFullAutoLoopResult,
) -> AiSandboxProviderFullAutoLoopResult:
    payload = result.to_payload()
    payload["run_fingerprint"] = ""
    return AiSandboxProviderFullAutoLoopResult(
        run_id=result.run_id,
        final_state=result.final_state,
        observer_report=result.observer_report,
        run_history_snapshot=result.run_history_snapshot,
        actor_inputs=result.actor_inputs,
        actor_outputs=result.actor_outputs,
        actor_call_order=result.actor_call_order,
        stop_reason=result.stop_reason,
        provider_called_count=result.provider_called_count,
        rounds_completed=result.rounds_completed,
        warnings=result.warnings,
        run_fingerprint=stable_fingerprint(payload),
    )


def _observer_report_with_rule_metadata(
    report: AiSandboxObserverReportSnapshot,
    state: AiSandboxSyntheticSandboxState,
) -> AiSandboxObserverReportSnapshot:
    return AiSandboxObserverReportSnapshot(
        report_id=report.report_id,
        run_id=report.run_id,
        state_fingerprint=report.state_fingerprint,
        round_index=report.round_index,
        public_summary_fingerprint=report.public_summary_fingerprint,
        timeline_event_ids=report.timeline_event_ids,
        stop_reason=report.stop_reason,
        metadata={**dict(report.metadata or {}), **_state_rule_metadata(state)},
        not_authoritative=True,
    )


def _run_history_with_rule_metadata(
    history: AiSandboxRunHistorySnapshot,
    state: AiSandboxSyntheticSandboxState,
) -> AiSandboxRunHistorySnapshot:
    return AiSandboxRunHistorySnapshot(
        snapshot_id=history.snapshot_id,
        run_id=history.run_id,
        state_fingerprint=history.state_fingerprint,
        report_id=history.report_id,
        checkpoint_reason=history.checkpoint_reason,
        created_at_label=history.created_at_label,
        metadata={**dict(history.metadata or {}), **_state_rule_metadata(state)},
        not_canonical_session_snapshot=True,
    )


def _state_rule_metadata(state: AiSandboxSyntheticSandboxState) -> Mapping[str, str]:
    metadata = dict(state.metadata or {})
    action_semantics_summary = summarize_action_semantics(state.timeline_events)
    return {
        "rule_cue_count": metadata.get("rule_cue_count", "0"),
        "rule_cue_types": metadata.get("rule_cue_types", ""),
        "discovered_clue_refs": metadata.get("discovered_clue_refs", ""),
        "uncertain_clue_refs": metadata.get("uncertain_clue_refs", ""),
        "remaining_core_clue_count": metadata.get("remaining_core_clue_count", ""),
        "clue_progression_fingerprint": metadata.get("clue_progression_fingerprint", ""),
        "stop_reason_from_rule_cue": metadata.get("stop_reason_from_rule_cue", ""),
        "rule_cues_not_authoritative": "true",
        "rule_cues_artifact_only": "true",
        "has_action_semantics": str(
            bool(action_semantics_summary["has_action_semantics"])
        ).lower(),
        "player_action_diversity_count": str(
            action_semantics_summary["player_action_diversity_count"]
        ),
        "scene_progression_count": str(
            action_semantics_summary["scene_progression_count"]
        ),
        "action_repetition_count": str(
            action_semantics_summary["action_repetition_count"]
        ),
        "action_diversity_score": str(
            action_semantics_summary["action_diversity_score"]
        ),
        "action_coherence_score": str(
            action_semantics_summary["action_coherence_score"]
        ),
        "action_semantics_fingerprint": str(
            action_semantics_summary["action_semantics_fingerprint"]
        ),
        **_state_prompt_context_metadata(metadata),
        **_state_turn_contract_metadata(metadata),
    }


def _state_prompt_context_metadata(metadata: Mapping[str, str]) -> Mapping[str, str]:
    return {
        key: str(metadata.get(key) or "")
        for key in PROMPT_CONTEXT_METADATA_KEYS
        if str(metadata.get(key) or "")
    }


def _state_turn_contract_metadata(metadata: Mapping[str, str]) -> Mapping[str, str]:
    if not metadata.get("turn_contract_stage"):
        return {}
    return {
        "turn_contract_stage": metadata.get("turn_contract_stage", ""),
        "turn_contract_error_code": metadata.get("turn_contract_error_code", ""),
        "turn_contract_missing_fields": metadata.get("turn_contract_missing_fields", ""),
        "turn_contract_wrong_type_fields": metadata.get(
            "turn_contract_wrong_type_fields",
            "",
        ),
        "turn_contract_invalid_enum_fields": metadata.get(
            "turn_contract_invalid_enum_fields",
            "",
        ),
        "turn_contract_repair_actions": metadata.get(
            "turn_contract_repair_actions",
            "",
        ),
        "turn_contract_repair_attempted": metadata.get(
            "turn_contract_repair_attempted",
            "",
        ),
        "turn_contract_repair_success": metadata.get(
            "turn_contract_repair_success",
            "",
        ),
        "turn_contract_actor_id": metadata.get("turn_contract_actor_id", ""),
        "turn_contract_actor_role": metadata.get("turn_contract_actor_role", ""),
        "raw_provider_body_persisted": metadata.get(
            "raw_provider_body_persisted",
            "false",
        ),
    }


def _csv_metadata(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        parts = [str(item) for item in value]
    else:
        parts = [str(value)]
    return tuple(dict.fromkeys(part.strip() for part in parts if part and part.strip()))


def _merge_csv(*values: Any) -> tuple[str, ...]:
    merged: list[str] = []
    for value in values:
        merged.extend(_csv_metadata(value))
    return tuple(dict.fromkeys(merged))


def _scan_payload_for_warnings(payload: Mapping[str, Any], *, prefix: str) -> tuple[str, ...]:
    warnings: list[str] = []
    for field, value in _iter_text(payload, root=prefix):
        warnings.extend(_marker_warnings(value, field))
    return tuple(warnings)


def _marker_warnings(value: str, field: str) -> tuple[str, ...]:
    lowered = value.casefold()
    warnings: list[str] = []
    if _contains_raw_marker(lowered):
        warnings.append(f"raw_marker_rejected:{field}")
    if _contains_secret_marker(lowered):
        warnings.append(f"secret_marker_rejected:{field}")
    if _contains_authoritative_marker(lowered):
        warnings.append(f"authoritative_marker_rejected:{field}")
    if _contains_review_or_table_loop_marker(lowered):
        warnings.append(f"review_or_loop_marker_rejected:{field}")
    if _contains_production_marker(lowered):
        warnings.append(f"production_marker_rejected:{field}")
    if _contains_production_db_marker(lowered):
        warnings.append(f"production_db_marker_rejected:{field}")
    return tuple(warnings)


def _iter_text(value: Any, *, root: str) -> tuple[tuple[str, str], ...]:
    items: list[tuple[str, str]] = []
    _collect_text(value, root=root, items=items)
    return tuple(items)


def _collect_text(value: Any, *, root: str, items: list[tuple[str, str]]) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            path = f"{root}.{key_text}"
            items.append((path, key_text))
            _collect_text(nested, root=path, items=items)
        return
    if isinstance(value, (list, tuple)):
        for index, nested in enumerate(value):
            _collect_text(nested, root=f"{root}.{index}", items=items)
        return
    if isinstance(value, str):
        items.append((root, value))


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> list[tuple[str, str]]:
    return [(f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items()]


def _provider_loop_fingerprint(*parts: object) -> str:
    return stable_fingerprint(
        {"provider_full_auto_loop": [str(part) for part in parts]}
    )


def _normalize_metadata(metadata: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for key, value in list(metadata.items())[:_MAX_METADATA_ITEMS]:
        normalized_key = str(key).strip()[:_MAX_METADATA_VALUE_LENGTH]
        if not normalized_key:
            continue
        normalized[normalized_key] = str(value).strip()[:_MAX_METADATA_VALUE_LENGTH]
    return normalized


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_optional_text(value: Any) -> str | None:
    text = _normalize_text(value)
    return text or None


def _coerce_role(value: AiSandboxActorRole | str) -> AiSandboxActorRole:
    return value if isinstance(value, AiSandboxActorRole) else AiSandboxActorRole(str(value))


def _coerce_event_kind(
    value: AiSandboxSyntheticEventKind | str,
) -> AiSandboxSyntheticEventKind:
    return (
        value
        if isinstance(value, AiSandboxSyntheticEventKind)
        else AiSandboxSyntheticEventKind(str(value))
    )


def _coerce_stop_reason(
    value: AiSandboxFullAutoStopReason | str | None,
) -> AiSandboxFullAutoStopReason | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxFullAutoStopReason)
        else AiSandboxFullAutoStopReason(str(value))
    )


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw provider body",
            "raw_provider_envelope",
            "raw_model_output",
            "raw session_json",
            "session_json",
        )
    )


def _contains_secret_marker(value: str) -> bool:
    return any(
        marker.casefold() in value
        for marker in (
            "AI_PLAYER_SECRET_MARKER",
            "private_notes",
            "secret_state_refs",
            "raw private background",
            "kp-only truth body",
            "hidden clue body",
        )
    )


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "draftaction",
            "reviewedaction",
            "authoritative action",
            "authoritative_apply",
            "canonical mutation",
            "canonical_state_mutated=true",
            "canonical_progression",
            "mutate_state",
            "autonomous canonical",
            "autonomous_canonical",
        )
    )


def _contains_review_or_table_loop_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "enqueue_review",
            "approve_action",
            "table_loop",
            "table-loop",
        )
    )


def _contains_production_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "production_ai_enabled",
            "production ai enabled",
            "real provider started",
        )
    )


def _contains_production_db_marker(value: str) -> bool:
    return "data/coc_runner.db" in value.replace("\\", "/")


def _payload_text(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
