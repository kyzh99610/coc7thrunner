from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoRunPlan,
    AiSandboxFullAutoStopReason,
    stable_fingerprint,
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


JsonObject = dict[str, Any]

_MAX_METADATA_ITEMS = 16
_MAX_METADATA_VALUE_LENGTH = 240


@dataclass(frozen=True)
class AiSandboxFullAutoFakeLoopInput:
    run_plan: AiSandboxFullAutoRunPlan
    scenario_artifact: AiSandboxGeneratedScenarioArtifact
    party_artifact: AiSandboxGeneratedPartyArtifact
    initial_state: AiSandboxSyntheticSandboxState | None = None
    scripted_seed: Mapping[str, str] | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        run_plan: AiSandboxFullAutoRunPlan,
        scenario_artifact: AiSandboxGeneratedScenarioArtifact,
        party_artifact: AiSandboxGeneratedPartyArtifact,
        initial_state: AiSandboxSyntheticSandboxState | None = None,
        scripted_seed: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxFullAutoFakeLoopInput":
        return cls(
            run_plan=run_plan,
            scenario_artifact=scenario_artifact,
            party_artifact=party_artifact,
            initial_state=initial_state,
            scripted_seed=_normalize_metadata(scripted_seed or {}),
            metadata=_normalize_metadata(metadata or {}),
        )


@dataclass(frozen=True)
class AiSandboxFullAutoFakeActorOutput:
    actor_id: str
    round_index: int
    event_kind: AiSandboxSyntheticEventKind
    visibility: AiSandboxSyntheticVisibility
    summary_fingerprint: str
    proposed_event_fingerprint: str
    clue_ids: tuple[str, ...] = ()
    location_ids: tuple[str, ...] = ()
    npc_ids: tuple[str, ...] = ()
    stop_reason: AiSandboxFullAutoStopReason | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "round_index": self.round_index,
            "event_kind": self.event_kind.value,
            "visibility": self.visibility.value,
            "summary_fingerprint": self.summary_fingerprint,
            "proposed_event_fingerprint": self.proposed_event_fingerprint,
            "clue_ids": list(self.clue_ids),
            "location_ids": list(self.location_ids),
            "npc_ids": list(self.npc_ids),
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
        }


@dataclass(frozen=True)
class AiSandboxFullAutoFakeLoopResult:
    run_id: str
    final_state: AiSandboxSyntheticSandboxState
    observer_report: AiSandboxObserverReportSnapshot
    run_history_snapshot: AiSandboxRunHistorySnapshot
    actor_outputs: tuple[AiSandboxFullAutoFakeActorOutput, ...]
    stop_reason: AiSandboxFullAutoStopReason
    rounds_completed: int
    warnings: tuple[str, ...]
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    requires_human_review_for_handoff: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "not_authoritative", True)
        object.__setattr__(self, "canonical_state_mutated", False)
        object.__setattr__(self, "requires_human_review_for_handoff", True)

    def to_payload(self) -> JsonObject:
        return {
            "run_id": self.run_id,
            "final_state": self.final_state.to_payload(),
            "observer_report": self.observer_report.to_payload(),
            "run_history_snapshot": self.run_history_snapshot.to_payload(),
            "actor_outputs": [output.to_payload() for output in self.actor_outputs],
            "stop_reason": self.stop_reason.value,
            "rounds_completed": self.rounds_completed,
            "warnings": list(self.warnings),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "requires_human_review_for_handoff": self.requires_human_review_for_handoff,
        }


class AiSandboxFullAutoFakeLoopService:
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
        loop_input: AiSandboxFullAutoFakeLoopInput,
    ) -> AiSandboxFullAutoFakeLoopResult:
        warnings = [*_input_warnings(loop_input)]
        if warnings:
            return self._safe_rejected_result(
                loop_input=loop_input,
                warnings=tuple(warnings),
            )

        plan = loop_input.run_plan
        scenario = loop_input.scenario_artifact
        party = loop_input.party_artifact
        seed = loop_input.scripted_seed or {}

        if not plan.validation.is_valid or not plan.can_start:
            return self._safe_rejected_result(
                loop_input=loop_input,
                warnings=("invalid_run_plan",),
            )
        if plan.scenario_ref is None or plan.scenario_ref.scenario_id != scenario.scenario_id:
            return self._safe_rejected_result(
                loop_input=loop_input,
                warnings=("scenario_id_mismatch",),
            )
        if plan.party_ref is None or plan.party_ref.party_id != party.party_id:
            return self._safe_rejected_result(
                loop_input=loop_input,
                warnings=("party_id_mismatch",),
            )
        scenario_validation = self._scenario_policy.validate_artifact(scenario)
        if not scenario_validation.is_valid:
            return self._safe_rejected_result(
                loop_input=loop_input,
                warnings=("invalid_scenario_artifact",),
            )
        party_validation = self._party_policy.validate_artifact(party)
        if not party_validation.is_valid:
            return self._safe_rejected_result(
                loop_input=loop_input,
                warnings=("invalid_party_artifact",),
            )

        actor_states = _initial_actor_states(loop_input)
        clue_exposures = _initial_clue_exposures(
            scenario=scenario,
            actor_ids=tuple(actor.actor_id for actor in plan.actors_in_order),
        )
        timeline_events: list[AiSandboxSyntheticTimelineEvent] = list(
            loop_input.initial_state.timeline_events if loop_input.initial_state else ()
        )
        memory_entries: list[AiSandboxSyntheticMemoryEntry] = list(
            loop_input.initial_state.memory_entries if loop_input.initial_state else ()
        )
        consequences: list[AiSandboxProposedConsequence] = list(
            loop_input.initial_state.proposed_consequences if loop_input.initial_state else ()
        )
        actor_outputs: list[AiSandboxFullAutoFakeActorOutput] = []
        stop_reason = AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED
        rounds_completed = 0

        for round_index in range(1, plan.loop_policy.max_rounds + 1):
            round_stopped = False
            for actor in plan.actors_in_order:
                scripted_stop = _scripted_stop(seed, round_index, actor.actor_id)
                event_kind = _event_kind_for(actor.role, scripted_stop)
                event_id = _event_id(run_id=plan.run_id, round_index=round_index, actor_id=actor.actor_id)
                clue_ids = _safe_clue_ids_for(
                    scenario=scenario,
                    actor_role=actor.role,
                    include_public_clue=actor.role == AiSandboxActorRole.KEEPER,
                )
                location_ids = _location_ids_for(scenario)
                npc_ids = _npc_ids_for(scenario)
                summary_fingerprint = _fake_fingerprint(
                    "summary",
                    plan.run_id,
                    round_index,
                    actor.actor_id,
                    event_kind.value,
                    seed.get("variant", ""),
                )
                proposed_event_fingerprint = _fake_fingerprint(
                    "proposal",
                    plan.run_id,
                    round_index,
                    actor.actor_id,
                    event_kind.value,
                    seed.get("variant", ""),
                )
                event = AiSandboxSyntheticTimelineEvent.build(
                    event_id=event_id,
                    round_index=round_index,
                    actor_id=actor.actor_id,
                    event_kind=event_kind,
                    visibility=_visibility_for(actor.role),
                    summary_fingerprint=summary_fingerprint,
                    proposed_event_fingerprint=proposed_event_fingerprint,
                    affected_actor_ids=_affected_actor_ids(plan, actor.actor_id),
                    clue_ids=clue_ids,
                    location_ids=location_ids,
                    npc_ids=npc_ids,
                    stop_reason=scripted_stop,
                    metadata={"source": "fake_full_auto_loop"},
                    not_authoritative=True,
                    canonical_state_mutated=False,
                )
                timeline_events.append(event)
                memory_entries.append(
                    AiSandboxSyntheticMemoryEntry.build(
                        memory_id=f"memory-{event_id}",
                        actor_id=actor.actor_id,
                        round_index=round_index,
                        visibility=event.visibility,
                        summary_fingerprint=summary_fingerprint,
                        source_event_ids=(event_id,),
                        metadata={"source": "fake_full_auto_loop"},
                        not_authoritative=True,
                    )
                )
                consequences.append(
                    AiSandboxProposedConsequence.build(
                        consequence_id=f"consequence-{event_id}",
                        source_event_id=event_id,
                        summary_fingerprint=_fake_fingerprint("consequence", event_id),
                        risk_level="low" if scripted_stop is None else "review_required",
                        requires_review_for_handoff=True,
                        metadata={"source": "fake_full_auto_loop"},
                        not_authoritative=True,
                    )
                )
                actor_outputs.append(
                    AiSandboxFullAutoFakeActorOutput(
                        actor_id=actor.actor_id,
                        round_index=round_index,
                        event_kind=event_kind,
                        visibility=event.visibility,
                        summary_fingerprint=summary_fingerprint,
                        proposed_event_fingerprint=proposed_event_fingerprint,
                        clue_ids=clue_ids,
                        location_ids=location_ids,
                        npc_ids=npc_ids,
                        stop_reason=scripted_stop,
                        metadata={"source": "fake_full_auto_loop"},
                        not_authoritative=True,
                    )
                )
                actor_states = _updated_actor_states(
                    actor_states=actor_states,
                    actor_id=actor.actor_id,
                    last_action_fingerprint=proposed_event_fingerprint,
                    round_index=round_index,
                )
                if actor.role == AiSandboxActorRole.KEEPER:
                    clue_exposures = _reveal_first_public_clue(
                        clue_exposures=clue_exposures,
                        event_id=event_id,
                        round_index=round_index,
                        actor_ids=tuple(actor.actor_id for actor in plan.actors_in_order),
                    )
                if scripted_stop is not None:
                    stop_reason = scripted_stop
                    round_stopped = True
                    break
            rounds_completed = round_index
            if round_stopped:
                break

        final_state = AiSandboxSyntheticSandboxState.build(
            sandbox_state_id=f"synthetic-state-{plan.run_id}",
            run_id=plan.run_id,
            scenario_id=scenario.scenario_id,
            party_id=party.party_id,
            round_index=rounds_completed,
            actor_states=actor_states,
            clue_exposures=clue_exposures,
            timeline_events=tuple(timeline_events),
            memory_entries=tuple(memory_entries),
            proposed_consequences=tuple(consequences),
            stop_reason=stop_reason,
            state_fingerprint="",
            metadata={"source": "fake_full_auto_loop"},
            not_authoritative=True,
            canonical_state_mutated=False,
        )
        final_state = _with_state_fingerprint(final_state, self._state_policy)
        validation = self._state_policy.validate_state(final_state)
        if not validation.is_valid:
            return self._safe_rejected_result(
                loop_input=loop_input,
                warnings=tuple(f"synthetic_state_invalid:{error.code.value}" for error in validation.violations),
            )
        observer_report = self._state_policy.to_observer_report_snapshot(final_state)
        run_history = self._state_policy.to_run_history_snapshot(final_state, observer_report)
        return AiSandboxFullAutoFakeLoopResult(
            run_id=plan.run_id,
            final_state=final_state,
            observer_report=observer_report,
            run_history_snapshot=run_history,
            actor_outputs=tuple(actor_outputs),
            stop_reason=stop_reason,
            rounds_completed=rounds_completed,
            warnings=(),
            not_authoritative=True,
            canonical_state_mutated=False,
            requires_human_review_for_handoff=True,
        )

    def _safe_rejected_result(
        self,
        *,
        loop_input: AiSandboxFullAutoFakeLoopInput,
        warnings: tuple[str, ...],
    ) -> AiSandboxFullAutoFakeLoopResult:
        plan = loop_input.run_plan
        state = loop_input.initial_state or AiSandboxSyntheticSandboxState.build(
            sandbox_state_id=f"synthetic-state-rejected-{plan.run_id or 'unknown'}",
            run_id=plan.run_id or "unknown-run",
            scenario_id=loop_input.scenario_artifact.scenario_id or "unknown-scenario",
            party_id=loop_input.party_artifact.party_id or "unknown-party",
            round_index=0,
            actor_states=_initial_actor_states(loop_input),
            clue_exposures=(),
            timeline_events=(),
            memory_entries=(),
            proposed_consequences=(),
            stop_reason=AiSandboxFullAutoStopReason.SAFETY_STOP,
            metadata={"source": "fake_full_auto_loop_rejected"},
            not_authoritative=True,
            canonical_state_mutated=False,
        )
        state = _with_state_fingerprint(state, self._state_policy)
        observer_report = self._state_policy.to_observer_report_snapshot(state)
        run_history = self._state_policy.to_run_history_snapshot(state, observer_report)
        return AiSandboxFullAutoFakeLoopResult(
            run_id=state.run_id,
            final_state=state,
            observer_report=observer_report,
            run_history_snapshot=run_history,
            actor_outputs=(),
            stop_reason=AiSandboxFullAutoStopReason.SAFETY_STOP,
            rounds_completed=0,
            warnings=warnings,
        )


def _input_warnings(loop_input: AiSandboxFullAutoFakeLoopInput) -> tuple[str, ...]:
    fields = [
        *_metadata_fields("metadata", loop_input.metadata or {}),
        *_metadata_fields("scripted_seed", loop_input.scripted_seed or {}),
    ]
    warnings: list[str] = []
    for field, value in fields:
        lowered = value.lower()
        if _contains_raw_marker(lowered):
            warnings.append(f"raw_marker_rejected:{field}")
        if _contains_secret_marker(lowered):
            warnings.append(f"secret_marker_rejected:{field}")
        if _contains_authoritative_marker(lowered):
            warnings.append(f"authoritative_marker_rejected:{field}")
        if _contains_review_or_table_loop_marker(lowered):
            warnings.append(f"review_or_table_loop_marker_rejected:{field}")
        if _contains_production_db_marker(lowered):
            warnings.append(f"production_db_marker_rejected:{field}")
    return tuple(warnings)


def _initial_actor_states(
    loop_input: AiSandboxFullAutoFakeLoopInput,
) -> tuple[AiSandboxSyntheticActorState, ...]:
    if loop_input.initial_state is not None:
        return loop_input.initial_state.actor_states
    return tuple(
        AiSandboxSyntheticActorState.build(
            actor_id=actor.actor_id,
            role=actor.role,
            display_name=actor.display_name,
            current_location_id=_first_location_id(loop_input.scenario_artifact),
            public_state_fingerprint=actor.public_profile_fingerprint,
            private_state_fingerprint=actor.private_profile_fingerprint,
            synthetic_memory_fingerprint=_fake_fingerprint(
                "initial-memory",
                loop_input.run_plan.run_id,
                actor.actor_id,
            ),
            last_action_fingerprint=None,
            metadata={"source": "fake_full_auto_loop"},
        )
        for actor in loop_input.run_plan.actors_in_order
    )


def _initial_clue_exposures(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact,
    actor_ids: tuple[str, ...],
) -> tuple[AiSandboxSyntheticClueExposure, ...]:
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
                    AiSandboxSyntheticClueExposureState.HIDDEN
                    if not is_public
                    else AiSandboxSyntheticClueExposureState.SHARED_DISCOVERY
                ),
                visibility=(
                    AiSandboxSyntheticVisibility.HIDDEN
                    if not is_public
                    else AiSandboxSyntheticVisibility.SHARED_DISCOVERY
                ),
                visible_to_actor_ids=actor_ids if is_public else _keeper_ids(actor_ids),
                exposed_round_index=0 if is_public else None,
                exposure_event_id=None,
                public_text_fingerprint=clue.public_text_fingerprint,
                kp_only_truth_fingerprint=clue.kp_only_truth_fingerprint,
                metadata={"source": "fake_full_auto_loop"},
            )
        )
    return tuple(exposures)


def _reveal_first_public_clue(
    *,
    clue_exposures: tuple[AiSandboxSyntheticClueExposure, ...],
    event_id: str,
    round_index: int,
    actor_ids: tuple[str, ...],
) -> tuple[AiSandboxSyntheticClueExposure, ...]:
    updated: list[AiSandboxSyntheticClueExposure] = []
    revealed = False
    for clue in clue_exposures:
        if (
            not revealed
            and clue.exposure_state == AiSandboxSyntheticClueExposureState.SHARED_DISCOVERY
            and clue.exposure_event_id is None
        ):
            updated.append(
                AiSandboxSyntheticClueExposure.build(
                    clue_id=clue.clue_id,
                    exposure_state=AiSandboxSyntheticClueExposureState.SHARED_DISCOVERY,
                    visibility=AiSandboxSyntheticVisibility.SHARED_DISCOVERY,
                    visible_to_actor_ids=actor_ids,
                    exposed_round_index=round_index,
                    exposure_event_id=event_id,
                    public_text_fingerprint=clue.public_text_fingerprint,
                    kp_only_truth_fingerprint=clue.kp_only_truth_fingerprint,
                    metadata=clue.metadata or {},
                )
            )
            revealed = True
        else:
            updated.append(clue)
    return tuple(updated)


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
            synthetic_memory_fingerprint=_fake_fingerprint(
                "synthetic-memory",
                actor.actor_id,
                round_index,
                last_action_fingerprint if actor.actor_id == actor_id else actor.synthetic_memory_fingerprint,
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


def _scripted_stop(
    seed: Mapping[str, str],
    round_index: int,
    actor_id: str,
) -> AiSandboxFullAutoStopReason | None:
    for reason, key in (
        (AiSandboxFullAutoStopReason.REPEATED_ACTION_LOOP, "repeated_action_loop_round"),
        (AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED, "combat_or_san_required_round"),
        (AiSandboxFullAutoStopReason.DICE_REQUIRED, "dice_required_round"),
        (AiSandboxFullAutoStopReason.USER_PAUSE, "user_pause_round"),
    ):
        if _int_or_none(seed.get(key)) == round_index:
            return reason
    if seed.get("safety_stop_actor_id") == actor_id and (
        _int_or_none(seed.get("safety_stop_round")) in {None, round_index}
    ):
        return AiSandboxFullAutoStopReason.SAFETY_STOP
    if seed.get("stop_reason") and _int_or_none(seed.get("stop_round")) == round_index:
        stop_actor_id = seed.get("stop_actor_id")
        if not stop_actor_id or stop_actor_id == actor_id:
            return AiSandboxFullAutoStopReason(str(seed["stop_reason"]))
    return None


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


def _visibility_for(role: AiSandboxActorRole) -> AiSandboxSyntheticVisibility:
    return (
        AiSandboxSyntheticVisibility.KP_ONLY
        if role == AiSandboxActorRole.KEEPER
        else AiSandboxSyntheticVisibility.ACTOR_PRIVATE
    )


def _affected_actor_ids(
    plan: AiSandboxFullAutoRunPlan,
    current_actor_id: str,
) -> tuple[str, ...]:
    return tuple(
        actor.actor_id
        for actor in plan.actors_in_order
        if actor.actor_id != current_actor_id and actor.role == AiSandboxActorRole.PLAYER
    )


def _safe_clue_ids_for(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact,
    actor_role: AiSandboxActorRole,
    include_public_clue: bool,
) -> tuple[str, ...]:
    if not include_public_clue:
        return ()
    public_clues = [
        clue.clue_id
        for clue in scenario.clue_refs
        if clue.visibility
        in {
            AiSandboxScenarioVisibility.PUBLIC,
            AiSandboxScenarioVisibility.SHARED_DISCOVERY,
        }
    ]
    return tuple(public_clues[:1]) if actor_role == AiSandboxActorRole.KEEPER else ()


def _location_ids_for(scenario: AiSandboxGeneratedScenarioArtifact) -> tuple[str, ...]:
    return tuple(location.location_id for location in scenario.location_refs[:1])


def _npc_ids_for(scenario: AiSandboxGeneratedScenarioArtifact) -> tuple[str, ...]:
    return tuple(npc.npc_id for npc in scenario.npc_refs[:1])


def _first_location_id(scenario: AiSandboxGeneratedScenarioArtifact) -> str | None:
    return scenario.location_refs[0].location_id if scenario.location_refs else None


def _keeper_ids(actor_ids: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(actor_id for actor_id in actor_ids if actor_id == "keeper") or actor_ids[:1]


def _event_id(*, run_id: str, round_index: int, actor_id: str) -> str:
    safe_actor_id = actor_id.replace("_", "-")
    return f"{run_id}-round-{round_index}-{safe_actor_id}"


def _with_state_fingerprint(
    state: AiSandboxSyntheticSandboxState,
    policy: AiSandboxSyntheticStatePolicy,
) -> AiSandboxSyntheticSandboxState:
    return AiSandboxSyntheticSandboxState.build(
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
        state_fingerprint=policy.compute_state_fingerprint(state),
        metadata=state.metadata or {},
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _fake_fingerprint(*parts: object) -> str:
    return stable_fingerprint({"fake_loop": [str(part) for part in parts]})


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> list[tuple[str, str]]:
    return [(f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items()]


def _normalize_metadata(metadata: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for key, value in list(metadata.items())[:_MAX_METADATA_ITEMS]:
        normalized_key = str(key).strip()[:_MAX_METADATA_VALUE_LENGTH]
        if not normalized_key:
            continue
        normalized[normalized_key] = str(value).strip()[:_MAX_METADATA_VALUE_LENGTH]
    return normalized


def _int_or_none(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw provider body",
            "raw_provider_envelope",
            "raw_model_output",
            "session_json",
        )
    )


def _contains_secret_marker(value: str) -> bool:
    return any(
        marker.lower() in value
        for marker in (
            "AI_PLAYER_SECRET_MARKER",
            "private_notes",
            "secret_state_refs",
            "hidden clue body",
        )
    )


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "DraftAction",
            "ReviewedAction",
            "authoritative action",
            "authoritative_apply",
            "canonical mutation",
            "canonical_state_mutated=true",
            "mutate_state",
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


def _contains_production_db_marker(value: str) -> bool:
    return "data/coc_runner.db" in value.replace("\\", "/")
