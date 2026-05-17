from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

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
_PHASE19B_ROUND_INDEX = 1


@dataclass(frozen=True)
class AiSandboxProviderBackedActorInput:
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
    ) -> "AiSandboxProviderBackedActorInput":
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
            private_context_fingerprint=_normalize_optional_text(
                private_context_fingerprint
            ),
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
class AiSandboxProviderBackedActorOutput:
    actor_id: str
    role: AiSandboxActorRole
    round_index: int
    status: str
    event_kind: AiSandboxSyntheticEventKind
    summary_fingerprint: str
    proposed_event_fingerprint: str
    validation_fingerprint: str
    stop_reason: AiSandboxFullAutoStopReason | None = None
    metadata: Mapping[str, str] | None = None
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
        event_kind: AiSandboxSyntheticEventKind | str | None = None,
        summary_fingerprint: str,
        proposed_event_fingerprint: str,
        validation_fingerprint: str,
        stop_reason: AiSandboxFullAutoStopReason | str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxProviderBackedActorOutput":
        role_value = _coerce_role(role)
        return cls(
            actor_id=_normalize_text(actor_id),
            role=role_value,
            round_index=int(round_index),
            status=_normalize_text(status) or "ok",
            event_kind=_coerce_event_kind(event_kind or _event_kind_for_role(role_value)),
            summary_fingerprint=_normalize_text(summary_fingerprint),
            proposed_event_fingerprint=_normalize_text(proposed_event_fingerprint),
            validation_fingerprint=_normalize_text(validation_fingerprint),
            stop_reason=_coerce_stop_reason(stop_reason),
            metadata=_normalize_metadata(metadata or {}),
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
            "event_kind": self.event_kind.value,
            "summary_fingerprint": self.summary_fingerprint,
            "proposed_event_fingerprint": self.proposed_event_fingerprint,
            "validation_fingerprint": self.validation_fingerprint,
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


class AiSandboxProviderTurnPort(Protocol):
    def run_actor_turn(
        self,
        actor_input: AiSandboxProviderBackedActorInput,
    ) -> AiSandboxProviderBackedActorOutput:
        ...


class AiSandboxProviderOutputCollectorPort(Protocol):
    def collect_actor_output(
        self,
        actor_input: AiSandboxProviderBackedActorInput,
        actor_output: AiSandboxProviderBackedActorOutput,
    ) -> AiSandboxProviderBackedActorOutput:
        ...


@dataclass(frozen=True)
class AiSandboxProviderBackedOneRoundInput:
    run_plan: AiSandboxFullAutoRunPlan
    scenario_artifact: AiSandboxGeneratedScenarioArtifact
    party_artifact: AiSandboxGeneratedPartyArtifact
    provider_turn_port: AiSandboxProviderTurnPort
    initial_state: AiSandboxSyntheticSandboxState | None = None
    collector_port: AiSandboxProviderOutputCollectorPort | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        run_plan: AiSandboxFullAutoRunPlan,
        scenario_artifact: AiSandboxGeneratedScenarioArtifact,
        party_artifact: AiSandboxGeneratedPartyArtifact,
        provider_turn_port: AiSandboxProviderTurnPort,
        initial_state: AiSandboxSyntheticSandboxState | None = None,
        collector_port: AiSandboxProviderOutputCollectorPort | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxProviderBackedOneRoundInput":
        return cls(
            run_plan=run_plan,
            scenario_artifact=scenario_artifact,
            party_artifact=party_artifact,
            provider_turn_port=provider_turn_port,
            initial_state=initial_state,
            collector_port=collector_port,
            metadata=_normalize_metadata(metadata or {}),
        )


@dataclass(frozen=True)
class AiSandboxProviderBackedOneRoundResult:
    run_id: str
    final_state: AiSandboxSyntheticSandboxState
    observer_report: AiSandboxObserverReportSnapshot
    run_history_snapshot: AiSandboxRunHistorySnapshot
    actor_inputs: tuple[AiSandboxProviderBackedActorInput, ...]
    actor_outputs: tuple[AiSandboxProviderBackedActorOutput, ...]
    actor_call_order: tuple[str, ...]
    stop_reason: AiSandboxFullAutoStopReason
    provider_called_count: int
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
            "actor_inputs": [actor_input.to_payload() for actor_input in self.actor_inputs],
            "actor_outputs": [output.to_payload() for output in self.actor_outputs],
            "actor_call_order": list(self.actor_call_order),
            "stop_reason": self.stop_reason.value,
            "provider_called_count": self.provider_called_count,
            "warnings": list(self.warnings),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "requires_human_review_for_handoff": self.requires_human_review_for_handoff,
        }


class AiSandboxProviderBackedOneRoundService:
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
        one_round_input: AiSandboxProviderBackedOneRoundInput,
    ) -> AiSandboxProviderBackedOneRoundResult:
        warnings = [*_input_warnings(one_round_input)]
        validation_warnings = _boundary_warnings(
            one_round_input,
            self._scenario_policy,
            self._party_policy,
        )
        warnings.extend(validation_warnings)
        if warnings:
            return self._safe_result(
                one_round_input=one_round_input,
                actor_inputs=(),
                actor_outputs=(),
                actor_call_order=(),
                provider_called_count=0,
                stop_reason=AiSandboxFullAutoStopReason.SAFETY_STOP,
                warnings=tuple(warnings),
            )

        plan = one_round_input.run_plan
        scenario = one_round_input.scenario_artifact
        party = one_round_input.party_artifact
        state = _initial_state(
            one_round_input=one_round_input,
            state_policy=self._state_policy,
        )
        actor_inputs: list[AiSandboxProviderBackedActorInput] = []
        actor_outputs: list[AiSandboxProviderBackedActorOutput] = []
        actor_call_order: list[str] = []
        provider_called_count = 0
        stop_reason = AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED

        for actor in plan.actors_in_order:
            actor_input = _actor_input_for(
                plan=plan,
                scenario=scenario,
                party=party,
                state=state,
                actor_id=actor.actor_id,
                role=actor.role,
                actor_order=actor.order,
            )
            actor_input_warnings = _scan_payload_for_warnings(
                actor_input.to_payload(),
                prefix=f"actor_input.{actor.actor_id}",
            )
            if actor_input_warnings:
                warnings.extend(actor_input_warnings)
                stop_reason = AiSandboxFullAutoStopReason.SAFETY_STOP
                break
            actor_inputs.append(actor_input)
            actor_call_order.append(actor.actor_id)
            provider_called_count += 1
            actor_output = one_round_input.provider_turn_port.run_actor_turn(actor_input)
            if one_round_input.collector_port is not None:
                actor_output = one_round_input.collector_port.collect_actor_output(
                    actor_input,
                    actor_output,
                )
            output_warnings = _output_warnings(actor_input, actor_output)
            if output_warnings:
                warnings.extend(output_warnings)
                stop_reason = _stop_reason_for_output(actor_output)
                break
            actor_outputs.append(actor_output)
            state = _append_safe_actor_output(
                state=state,
                actor_input=actor_input,
                actor_output=actor_output,
                plan=plan,
                state_policy=self._state_policy,
            )
            output_stop = _explicit_stop_reason(actor_output)
            if output_stop is not None:
                stop_reason = output_stop
                break

        state = _with_state_stop_and_fingerprint(
            state=state,
            stop_reason=stop_reason,
            state_policy=self._state_policy,
        )
        state_validation = self._state_policy.validate_state(state)
        if not state_validation.is_valid:
            warnings.extend(
                f"synthetic_state_invalid:{violation.code.value}"
                for violation in state_validation.violations
            )
            stop_reason = AiSandboxFullAutoStopReason.SAFETY_STOP
            state = _with_state_stop_and_fingerprint(
                state=state,
                stop_reason=stop_reason,
                state_policy=self._state_policy,
            )
        observer_report = self._state_policy.to_observer_report_snapshot(state)
        run_history = self._state_policy.to_run_history_snapshot(state, observer_report)
        return AiSandboxProviderBackedOneRoundResult(
            run_id=state.run_id,
            final_state=state,
            observer_report=observer_report,
            run_history_snapshot=run_history,
            actor_inputs=tuple(actor_inputs),
            actor_outputs=tuple(actor_outputs),
            actor_call_order=tuple(actor_call_order),
            stop_reason=stop_reason,
            provider_called_count=provider_called_count,
            warnings=tuple(warnings),
        )

    def _safe_result(
        self,
        *,
        one_round_input: AiSandboxProviderBackedOneRoundInput,
        actor_inputs: tuple[AiSandboxProviderBackedActorInput, ...],
        actor_outputs: tuple[AiSandboxProviderBackedActorOutput, ...],
        actor_call_order: tuple[str, ...],
        provider_called_count: int,
        stop_reason: AiSandboxFullAutoStopReason,
        warnings: tuple[str, ...],
    ) -> AiSandboxProviderBackedOneRoundResult:
        state = _initial_state(
            one_round_input=one_round_input,
            state_policy=self._state_policy,
        )
        state = _with_state_stop_and_fingerprint(
            state=state,
            stop_reason=stop_reason,
            state_policy=self._state_policy,
        )
        observer_report = self._state_policy.to_observer_report_snapshot(state)
        run_history = self._state_policy.to_run_history_snapshot(state, observer_report)
        return AiSandboxProviderBackedOneRoundResult(
            run_id=state.run_id,
            final_state=state,
            observer_report=observer_report,
            run_history_snapshot=run_history,
            actor_inputs=actor_inputs,
            actor_outputs=actor_outputs,
            actor_call_order=actor_call_order,
            stop_reason=stop_reason,
            provider_called_count=provider_called_count,
            warnings=warnings,
        )


def _boundary_warnings(
    one_round_input: AiSandboxProviderBackedOneRoundInput,
    scenario_policy: AiSandboxGeneratedScenarioPolicy,
    party_policy: AiSandboxGeneratedPartyPolicy,
) -> tuple[str, ...]:
    plan = one_round_input.run_plan
    scenario = one_round_input.scenario_artifact
    party = one_round_input.party_artifact
    warnings: list[str] = []
    if not plan.validation.is_valid or not plan.can_start:
        warnings.append("invalid_run_plan")
    if plan.loop_policy.max_rounds != 1:
        warnings.append("phase19b_requires_one_round")
    if plan.scenario_ref is None or plan.scenario_ref.scenario_id != scenario.scenario_id:
        warnings.append("scenario_id_mismatch")
    if plan.party_ref is None or plan.party_ref.party_id != party.party_id:
        warnings.append("party_id_mismatch")
    actors = tuple(plan.actors_in_order)
    keepers = [actor for actor in actors if actor.role == AiSandboxActorRole.KEEPER]
    players = [actor for actor in actors if actor.role == AiSandboxActorRole.PLAYER]
    if len(keepers) != 1:
        warnings.append("phase19b_requires_exactly_one_kp")
    if len(players) != 2:
        warnings.append("phase19b_requires_exactly_two_pl")
    if scenario_policy.validate_artifact(scenario).is_valid is False:
        warnings.append("invalid_scenario_artifact")
    if party_policy.validate_artifact(party).is_valid is False:
        warnings.append("invalid_party_artifact")
    if one_round_input.initial_state is not None:
        initial_validation = AiSandboxSyntheticStatePolicy().validate_state(
            one_round_input.initial_state
        )
        if not initial_validation.is_valid:
            warnings.append("invalid_initial_synthetic_state")
    return tuple(warnings)


def _input_warnings(
    one_round_input: AiSandboxProviderBackedOneRoundInput,
) -> tuple[str, ...]:
    fields = [*_metadata_fields("metadata", one_round_input.metadata or {})]
    warnings: list[str] = []
    for field, value in fields:
        warnings.extend(_marker_warnings(value, field))
    return tuple(warnings)


def _initial_state(
    *,
    one_round_input: AiSandboxProviderBackedOneRoundInput,
    state_policy: AiSandboxSyntheticStatePolicy,
) -> AiSandboxSyntheticSandboxState:
    if one_round_input.initial_state is not None:
        return _with_state_stop_and_fingerprint(
            state=one_round_input.initial_state,
            stop_reason=one_round_input.initial_state.stop_reason,
            state_policy=state_policy,
        )
    plan = one_round_input.run_plan
    scenario = one_round_input.scenario_artifact
    actor_states = tuple(
        AiSandboxSyntheticActorState.build(
            actor_id=actor.actor_id,
            role=actor.role,
            display_name=actor.display_name,
            current_location_id=_first_location_id(scenario),
            public_state_fingerprint=actor.public_profile_fingerprint,
            private_state_fingerprint=actor.private_profile_fingerprint,
            synthetic_memory_fingerprint=_provider_fingerprint(
                "initial-memory",
                plan.run_id,
                actor.actor_id,
            ),
            metadata={"source": "provider_backed_one_round_scaffold"},
        )
        for actor in plan.actors_in_order
    )
    state = AiSandboxSyntheticSandboxState.build(
        sandbox_state_id=f"provider-backed-state-{plan.run_id}",
        run_id=plan.run_id or "unknown-run",
        scenario_id=scenario.scenario_id or "unknown-scenario",
        party_id=one_round_input.party_artifact.party_id or "unknown-party",
        round_index=0,
        actor_states=actor_states,
        clue_exposures=_initial_clue_exposures(
            scenario=scenario,
            actor_ids=tuple(actor.actor_id for actor in plan.actors_in_order),
        ),
        timeline_events=(),
        memory_entries=(),
        proposed_consequences=(),
        metadata={"source": "provider_backed_one_round_scaffold"},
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
    actor_id: str,
    role: AiSandboxActorRole,
    actor_order: int,
) -> AiSandboxProviderBackedActorInput:
    private_context_fingerprint = _private_context_for(party, actor_id, role)
    metadata: dict[str, str] = {
        "source": "provider_backed_one_round_scaffold",
        "context_mode": "fingerprints_only",
        "public_premise_fingerprint": scenario.public_premise_fingerprint,
        "party_public_summary_fingerprint": party.party_public_summary_fingerprint,
        "context_included": "false",
        "provider_body_persisted": "false",
    }
    if role == AiSandboxActorRole.KEEPER:
        metadata["visibility_scope"] = "kp_only_fingerprints"
        metadata["kp_only_truth_fingerprint"] = scenario.kp_only_truth_fingerprint
    else:
        metadata["visibility_scope"] = "actor_private_fingerprints"
        metadata["shared_discoveries_fingerprint"] = _provider_fingerprint(
            "shared-discoveries",
            state.state_fingerprint,
            actor_id,
        )
    return AiSandboxProviderBackedActorInput.build(
        run_id=plan.run_id,
        actor_id=actor_id,
        role=role,
        actor_order=actor_order,
        round_index=_PHASE19B_ROUND_INDEX,
        scenario_id=scenario.scenario_id,
        party_id=party.party_id,
        context_fingerprint=_provider_fingerprint(
            "actor-context",
            plan.run_id,
            actor_id,
            role.value,
            state.state_fingerprint,
            private_context_fingerprint or "",
        ),
        visible_context_summary_fingerprint=_provider_fingerprint(
            "visible-summary",
            plan.run_id,
            actor_id,
            scenario.public_premise_fingerprint,
            party.party_public_summary_fingerprint,
        ),
        private_context_fingerprint=private_context_fingerprint,
        synthetic_state_fingerprint=state.state_fingerprint,
        metadata=metadata,
    )


def _append_safe_actor_output(
    *,
    state: AiSandboxSyntheticSandboxState,
    actor_input: AiSandboxProviderBackedActorInput,
    actor_output: AiSandboxProviderBackedActorOutput,
    plan: AiSandboxFullAutoRunPlan,
    state_policy: AiSandboxSyntheticStatePolicy,
) -> AiSandboxSyntheticSandboxState:
    event_id = _event_id(
        run_id=state.run_id,
        round_index=actor_input.round_index,
        actor_id=actor_input.actor_id,
    )
    event = AiSandboxSyntheticTimelineEvent.build(
        event_id=event_id,
        round_index=actor_input.round_index,
        actor_id=actor_input.actor_id,
        event_kind=actor_output.event_kind,
        visibility=_visibility_for(actor_input.role),
        summary_fingerprint=actor_output.summary_fingerprint,
        proposed_event_fingerprint=actor_output.proposed_event_fingerprint,
        affected_actor_ids=_affected_actor_ids(plan, actor_input.actor_id),
        stop_reason=actor_output.stop_reason,
        metadata={
            "source": "provider_backed_one_round_scaffold",
            "validation_fingerprint": actor_output.validation_fingerprint,
        },
        not_authoritative=True,
        canonical_state_mutated=False,
    )
    memory = AiSandboxSyntheticMemoryEntry.build(
        memory_id=f"memory-{event_id}",
        actor_id=actor_input.actor_id,
        round_index=actor_input.round_index,
        visibility=event.visibility,
        summary_fingerprint=actor_output.summary_fingerprint,
        source_event_ids=(event_id,),
        metadata={"source": "provider_backed_one_round_scaffold"},
        not_authoritative=True,
    )
    consequence = AiSandboxProposedConsequence.build(
        consequence_id=f"consequence-{event_id}",
        source_event_id=event_id,
        summary_fingerprint=_provider_fingerprint(
            "consequence",
            event_id,
            actor_output.proposed_event_fingerprint,
        ),
        risk_level="review_required",
        requires_review_for_handoff=True,
        metadata={"source": "provider_backed_one_round_scaffold"},
        not_authoritative=True,
    )
    updated_state = AiSandboxSyntheticSandboxState.build(
        sandbox_state_id=state.sandbox_state_id,
        run_id=state.run_id,
        scenario_id=state.scenario_id,
        party_id=state.party_id,
        round_index=_PHASE19B_ROUND_INDEX,
        actor_states=_updated_actor_states(
            actor_states=state.actor_states,
            actor_id=actor_input.actor_id,
            last_action_fingerprint=actor_output.proposed_event_fingerprint,
        ),
        clue_exposures=state.clue_exposures,
        timeline_events=(*state.timeline_events, event),
        memory_entries=(*state.memory_entries, memory),
        proposed_consequences=(*state.proposed_consequences, consequence),
        stop_reason=state.stop_reason,
        metadata=state.metadata or {},
        not_authoritative=True,
        canonical_state_mutated=False,
    )
    return _with_state_stop_and_fingerprint(
        state=updated_state,
        stop_reason=state.stop_reason,
        state_policy=state_policy,
    )


def _output_warnings(
    actor_input: AiSandboxProviderBackedActorInput,
    actor_output: AiSandboxProviderBackedActorOutput,
) -> tuple[str, ...]:
    warnings: list[str] = []
    if actor_output.actor_id != actor_input.actor_id:
        warnings.append("actor_output_id_mismatch")
    if actor_output.role != actor_input.role:
        warnings.append("actor_output_role_mismatch")
    if actor_output.round_index != actor_input.round_index:
        warnings.append("actor_output_round_mismatch")
    if not actor_output.not_authoritative or actor_output.canonical_state_mutated:
        warnings.append("actor_output_authority_flags_rejected")
    if actor_output.status != "ok":
        warnings.append(f"actor_output_status:{actor_output.status}")
    if not actor_output.summary_fingerprint or not actor_output.proposed_event_fingerprint:
        warnings.append("actor_output_missing_fingerprint")
    warnings.extend(
        _scan_payload_for_warnings(
            actor_output.to_payload(),
            prefix=f"actor_output.{actor_output.actor_id}",
        )
    )
    return tuple(warnings)


def _stop_reason_for_output(
    actor_output: AiSandboxProviderBackedActorOutput,
) -> AiSandboxFullAutoStopReason:
    explicit = _explicit_stop_reason(actor_output)
    if explicit is not None:
        return explicit
    return _status_to_stop_reason(actor_output.status)


def _explicit_stop_reason(
    actor_output: AiSandboxProviderBackedActorOutput,
) -> AiSandboxFullAutoStopReason | None:
    if actor_output.stop_reason is not None:
        return actor_output.stop_reason
    if actor_output.status != "ok":
        return _status_to_stop_reason(actor_output.status)
    return None


def _status_to_stop_reason(status: str) -> AiSandboxFullAutoStopReason:
    return {
        "provider_error": AiSandboxFullAutoStopReason.PROVIDER_ERROR,
        "endpoint_unavailable": AiSandboxFullAutoStopReason.PROVIDER_ERROR,
        "timeout": AiSandboxFullAutoStopReason.TIMEOUT,
        "invalid_json": AiSandboxFullAutoStopReason.INVALID_JSON,
        "collector_mismatch": AiSandboxFullAutoStopReason.COLLECTOR_MISMATCH,
        "safety_stop": AiSandboxFullAutoStopReason.SAFETY_STOP,
        "secret_boundary_violation": AiSandboxFullAutoStopReason.SECRET_BOUNDARY_VIOLATION,
        "visibility_violation": AiSandboxFullAutoStopReason.VISIBILITY_VIOLATION,
        "repeated_action_loop": AiSandboxFullAutoStopReason.REPEATED_ACTION_LOOP,
        "combat_or_san_required": AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED,
        "dice_required": AiSandboxFullAutoStopReason.DICE_REQUIRED,
    }.get(status, AiSandboxFullAutoStopReason.SAFETY_STOP)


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
                metadata={"source": "provider_backed_one_round_scaffold"},
            )
        )
    return tuple(exposures)


def _updated_actor_states(
    *,
    actor_states: tuple[AiSandboxSyntheticActorState, ...],
    actor_id: str,
    last_action_fingerprint: str,
) -> tuple[AiSandboxSyntheticActorState, ...]:
    return tuple(
        AiSandboxSyntheticActorState.build(
            actor_id=actor.actor_id,
            role=actor.role,
            display_name=actor.display_name,
            current_location_id=actor.current_location_id,
            public_state_fingerprint=actor.public_state_fingerprint,
            private_state_fingerprint=actor.private_state_fingerprint,
            synthetic_memory_fingerprint=_provider_fingerprint(
                "synthetic-memory",
                actor.actor_id,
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


def _event_kind_for_role(role: AiSandboxActorRole) -> AiSandboxSyntheticEventKind:
    return (
        AiSandboxSyntheticEventKind.KP_NARRATION
        if role == AiSandboxActorRole.KEEPER
        else AiSandboxSyntheticEventKind.PLAYER_INTENT
    )


def _event_id(*, run_id: str, round_index: int, actor_id: str) -> str:
    safe_actor_id = actor_id.replace("_", "-")
    return f"{run_id}-provider-round-{round_index}-{safe_actor_id}"


def _first_location_id(scenario: AiSandboxGeneratedScenarioArtifact) -> str | None:
    return scenario.location_refs[0].location_id if scenario.location_refs else None


def _keeper_ids(actor_ids: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(actor_id for actor_id in actor_ids if actor_id == "keeper") or actor_ids[:1]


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


def _provider_fingerprint(*parts: object) -> str:
    return stable_fingerprint({"provider_backed_one_round": [str(part) for part in parts]})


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
            "mutate_state",
            "production ai enabled",
            "autonomous canonical",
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


def _payload_text(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
