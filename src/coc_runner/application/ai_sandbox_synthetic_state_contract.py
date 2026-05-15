from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


JsonObject = dict[str, Any]

MAX_SYNTHETIC_STATE_LABEL_LENGTH = 160
MAX_SYNTHETIC_STATE_METADATA_ITEMS = 16
MAX_SYNTHETIC_STATE_METADATA_VALUE_LENGTH = 240
MIN_SYNTHETIC_PLAYER_ACTORS = 2
MAX_SYNTHETIC_PLAYER_ACTORS = 4


class AiSandboxSyntheticEventKind(StrEnum):
    KP_NARRATION = "kp_narration"
    PLAYER_INTENT = "player_intent"
    CLUE_EXPOSURE = "clue_exposure"
    LOCATION_CHANGE = "location_change"
    NPC_INTERACTION = "npc_interaction"
    OBSERVATION = "observation"
    RULES_REQUIRED = "rules_required"
    COMBAT_OR_SAN_TRIGGER = "combat_or_san_trigger"
    SYSTEM_STOP = "system_stop"
    USER_PAUSE = "user_pause"


class AiSandboxSyntheticVisibility(StrEnum):
    PUBLIC = "public"
    KP_ONLY = "kp_only"
    ACTOR_PRIVATE = "actor_private"
    SHARED_DISCOVERY = "shared_discovery"
    HIDDEN = "hidden"


class AiSandboxSyntheticClueExposureState(StrEnum):
    HIDDEN = "hidden"
    KP_ONLY = "kp_only"
    REVEALED = "revealed"
    SHARED_DISCOVERY = "shared_discovery"


class AiSandboxSyntheticStateViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class AiSandboxSyntheticStateViolationCode(StrEnum):
    MISSING_SANDBOX_STATE_ID = "missing_sandbox_state_id"
    MISSING_RUN_ID = "missing_run_id"
    MISSING_SCENARIO_ID = "missing_scenario_id"
    MISSING_PARTY_ID = "missing_party_id"
    INVALID_ROUND_INDEX = "invalid_round_index"
    INVALID_KP_COUNT = "invalid_kp_count"
    INVALID_PL_COUNT = "invalid_pl_count"
    DUPLICATE_ACTOR_ID = "duplicate_actor_id"
    DUPLICATE_TIMELINE_EVENT_ID = "duplicate_timeline_event_id"
    DUPLICATE_MEMORY_ID = "duplicate_memory_id"
    DUPLICATE_CLUE_EXPOSURE_ID = "duplicate_clue_exposure_id"
    UNKNOWN_EVENT_ACTOR = "unknown_event_actor"
    UNKNOWN_AFFECTED_ACTOR = "unknown_affected_actor"
    UNKNOWN_MEMORY_SOURCE_EVENT = "unknown_memory_source_event"
    UNKNOWN_CONSEQUENCE_SOURCE_EVENT = "unknown_consequence_source_event"
    UNKNOWN_CLUE_VISIBLE_ACTOR = "unknown_clue_visible_actor"
    CANONICAL_STATE_MUTATION_REJECTED = "canonical_state_mutation_rejected"
    NOT_AUTHORITATIVE_REQUIRED = "not_authoritative_required"
    REVIEW_HANDOFF_REQUIRED = "review_handoff_required"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"
    PRODUCTION_DB_MARKER_REJECTED = "production_db_marker_rejected"
    SECRET_CLUE_VISIBILITY_VIOLATION = "secret_clue_visibility_violation"


@dataclass(frozen=True)
class AiSandboxSyntheticActorState:
    actor_id: str
    role: AiSandboxActorRole
    display_name: str
    public_state_fingerprint: str
    synthetic_memory_fingerprint: str
    current_location_id: str | None = None
    private_state_fingerprint: str | None = None
    last_action_fingerprint: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        actor_id: str,
        role: AiSandboxActorRole | str,
        display_name: str,
        public_state_fingerprint: str,
        synthetic_memory_fingerprint: str,
        current_location_id: str | None = None,
        private_state_fingerprint: str | None = None,
        last_action_fingerprint: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxSyntheticActorState":
        return cls(
            actor_id=_normalize_required_text(actor_id),
            role=_coerce_actor_role(role),
            display_name=_normalize_required_text(display_name),
            public_state_fingerprint=_normalize_required_text(public_state_fingerprint),
            synthetic_memory_fingerprint=_normalize_required_text(
                synthetic_memory_fingerprint
            ),
            current_location_id=_normalize_optional_text(current_location_id),
            private_state_fingerprint=_normalize_optional_text(private_state_fingerprint),
            last_action_fingerprint=_normalize_optional_text(last_action_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "role": self.role.value,
            "display_name": self.display_name,
            "current_location_id": self.current_location_id,
            "public_state_fingerprint": self.public_state_fingerprint,
            "private_state_fingerprint": self.private_state_fingerprint,
            "synthetic_memory_fingerprint": self.synthetic_memory_fingerprint,
            "last_action_fingerprint": self.last_action_fingerprint,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxSyntheticClueExposure:
    clue_id: str
    exposure_state: AiSandboxSyntheticClueExposureState
    visibility: AiSandboxSyntheticVisibility
    visible_to_actor_ids: tuple[str, ...]
    exposed_round_index: int | None = None
    exposure_event_id: str | None = None
    public_text_fingerprint: str | None = None
    kp_only_truth_fingerprint: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        clue_id: str,
        exposure_state: AiSandboxSyntheticClueExposureState | str,
        visibility: AiSandboxSyntheticVisibility | str,
        visible_to_actor_ids: Sequence[Any],
        exposed_round_index: int | None = None,
        exposure_event_id: str | None = None,
        public_text_fingerprint: str | None = None,
        kp_only_truth_fingerprint: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxSyntheticClueExposure":
        return cls(
            clue_id=_normalize_required_text(clue_id),
            exposure_state=_coerce_exposure_state(exposure_state),
            visibility=_coerce_visibility(visibility),
            visible_to_actor_ids=_normalize_text_tuple(visible_to_actor_ids),
            exposed_round_index=(
                int(exposed_round_index) if exposed_round_index is not None else None
            ),
            exposure_event_id=_normalize_optional_text(exposure_event_id),
            public_text_fingerprint=_normalize_optional_text(public_text_fingerprint),
            kp_only_truth_fingerprint=_normalize_optional_text(kp_only_truth_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "clue_id": self.clue_id,
            "exposure_state": self.exposure_state.value,
            "visibility": self.visibility.value,
            "visible_to_actor_ids": list(self.visible_to_actor_ids),
            "exposed_round_index": self.exposed_round_index,
            "exposure_event_id": self.exposure_event_id,
            "public_text_fingerprint": self.public_text_fingerprint,
            "kp_only_truth_fingerprint": self.kp_only_truth_fingerprint,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxSyntheticTimelineEvent:
    event_id: str
    round_index: int
    actor_id: str | None
    event_kind: AiSandboxSyntheticEventKind
    visibility: AiSandboxSyntheticVisibility
    summary_fingerprint: str
    proposed_event_fingerprint: str
    affected_actor_ids: tuple[str, ...] = ()
    clue_ids: tuple[str, ...] = ()
    location_ids: tuple[str, ...] = ()
    npc_ids: tuple[str, ...] = ()
    stop_reason: AiSandboxFullAutoStopReason | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        event_id: str,
        round_index: int,
        actor_id: str | None,
        event_kind: AiSandboxSyntheticEventKind | str,
        visibility: AiSandboxSyntheticVisibility | str,
        summary_fingerprint: str,
        proposed_event_fingerprint: str,
        affected_actor_ids: Sequence[Any] = (),
        clue_ids: Sequence[Any] = (),
        location_ids: Sequence[Any] = (),
        npc_ids: Sequence[Any] = (),
        stop_reason: AiSandboxFullAutoStopReason | str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxSyntheticTimelineEvent":
        return cls(
            event_id=_normalize_required_text(event_id),
            round_index=int(round_index),
            actor_id=_normalize_optional_text(actor_id),
            event_kind=_coerce_event_kind(event_kind),
            visibility=_coerce_visibility(visibility),
            summary_fingerprint=_normalize_required_text(summary_fingerprint),
            proposed_event_fingerprint=_normalize_required_text(proposed_event_fingerprint),
            affected_actor_ids=_normalize_text_tuple(affected_actor_ids),
            clue_ids=_normalize_text_tuple(clue_ids),
            location_ids=_normalize_text_tuple(location_ids),
            npc_ids=_normalize_text_tuple(npc_ids),
            stop_reason=_coerce_stop_reason(stop_reason),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "event_id": self.event_id,
            "round_index": self.round_index,
            "actor_id": self.actor_id,
            "event_kind": self.event_kind.value,
            "visibility": self.visibility.value,
            "summary_fingerprint": self.summary_fingerprint,
            "proposed_event_fingerprint": self.proposed_event_fingerprint,
            "affected_actor_ids": list(self.affected_actor_ids),
            "clue_ids": list(self.clue_ids),
            "location_ids": list(self.location_ids),
            "npc_ids": list(self.npc_ids),
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxSyntheticMemoryEntry:
    memory_id: str
    round_index: int
    visibility: AiSandboxSyntheticVisibility
    summary_fingerprint: str
    source_event_ids: tuple[str, ...]
    actor_id: str | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True

    @classmethod
    def build(
        cls,
        *,
        memory_id: str,
        round_index: int,
        visibility: AiSandboxSyntheticVisibility | str,
        summary_fingerprint: str,
        source_event_ids: Sequence[Any],
        actor_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
    ) -> "AiSandboxSyntheticMemoryEntry":
        return cls(
            memory_id=_normalize_required_text(memory_id),
            round_index=int(round_index),
            visibility=_coerce_visibility(visibility),
            summary_fingerprint=_normalize_required_text(summary_fingerprint),
            source_event_ids=_normalize_text_tuple(source_event_ids),
            actor_id=_normalize_optional_text(actor_id),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
        )

    def to_payload(self) -> JsonObject:
        return {
            "memory_id": self.memory_id,
            "actor_id": self.actor_id,
            "round_index": self.round_index,
            "visibility": self.visibility.value,
            "summary_fingerprint": self.summary_fingerprint,
            "source_event_ids": list(self.source_event_ids),
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
        }


@dataclass(frozen=True)
class AiSandboxProposedConsequence:
    consequence_id: str
    source_event_id: str
    summary_fingerprint: str
    risk_level: str
    requires_review_for_handoff: bool = True
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True

    @classmethod
    def build(
        cls,
        *,
        consequence_id: str,
        source_event_id: str,
        summary_fingerprint: str,
        risk_level: str,
        requires_review_for_handoff: bool = True,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
    ) -> "AiSandboxProposedConsequence":
        return cls(
            consequence_id=_normalize_required_text(consequence_id),
            source_event_id=_normalize_required_text(source_event_id),
            summary_fingerprint=_normalize_required_text(summary_fingerprint),
            risk_level=_normalize_required_text(risk_level),
            requires_review_for_handoff=bool(requires_review_for_handoff),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
        )

    def to_payload(self) -> JsonObject:
        return {
            "consequence_id": self.consequence_id,
            "source_event_id": self.source_event_id,
            "summary_fingerprint": self.summary_fingerprint,
            "risk_level": self.risk_level,
            "requires_review_for_handoff": self.requires_review_for_handoff,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
        }


@dataclass(frozen=True)
class AiSandboxSyntheticSandboxState:
    sandbox_state_id: str
    run_id: str
    scenario_id: str
    party_id: str
    round_index: int
    actor_states: tuple[AiSandboxSyntheticActorState, ...]
    clue_exposures: tuple[AiSandboxSyntheticClueExposure, ...]
    timeline_events: tuple[AiSandboxSyntheticTimelineEvent, ...]
    memory_entries: tuple[AiSandboxSyntheticMemoryEntry, ...]
    proposed_consequences: tuple[AiSandboxProposedConsequence, ...]
    stop_reason: AiSandboxFullAutoStopReason | None = None
    state_fingerprint: str = ""
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        sandbox_state_id: str,
        run_id: str,
        scenario_id: str,
        party_id: str,
        round_index: int,
        actor_states: Sequence[AiSandboxSyntheticActorState],
        clue_exposures: Sequence[AiSandboxSyntheticClueExposure] = (),
        timeline_events: Sequence[AiSandboxSyntheticTimelineEvent] = (),
        memory_entries: Sequence[AiSandboxSyntheticMemoryEntry] = (),
        proposed_consequences: Sequence[AiSandboxProposedConsequence] = (),
        stop_reason: AiSandboxFullAutoStopReason | str | None = None,
        state_fingerprint: str = "",
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxSyntheticSandboxState":
        return cls(
            sandbox_state_id=_normalize_required_text(sandbox_state_id),
            run_id=_normalize_required_text(run_id),
            scenario_id=_normalize_required_text(scenario_id),
            party_id=_normalize_required_text(party_id),
            round_index=int(round_index),
            actor_states=tuple(actor_states),
            clue_exposures=tuple(clue_exposures),
            timeline_events=tuple(timeline_events),
            memory_entries=tuple(memory_entries),
            proposed_consequences=tuple(proposed_consequences),
            stop_reason=_coerce_stop_reason(stop_reason),
            state_fingerprint=_normalize_required_text(state_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "sandbox_state_id": self.sandbox_state_id,
            "run_id": self.run_id,
            "scenario_id": self.scenario_id,
            "party_id": self.party_id,
            "round_index": self.round_index,
            "actor_states": [actor.to_payload() for actor in self.actor_states],
            "clue_exposures": [clue.to_payload() for clue in self.clue_exposures],
            "timeline_events": [event.to_payload() for event in self.timeline_events],
            "memory_entries": [entry.to_payload() for entry in self.memory_entries],
            "proposed_consequences": [
                consequence.to_payload() for consequence in self.proposed_consequences
            ],
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "state_fingerprint": self.state_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxObserverReportSnapshot:
    report_id: str
    run_id: str
    state_fingerprint: str
    round_index: int
    public_summary_fingerprint: str
    timeline_event_ids: tuple[str, ...]
    stop_reason: AiSandboxFullAutoStopReason | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "report_id": self.report_id,
            "run_id": self.run_id,
            "state_fingerprint": self.state_fingerprint,
            "round_index": self.round_index,
            "public_summary_fingerprint": self.public_summary_fingerprint,
            "timeline_event_ids": list(self.timeline_event_ids),
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
        }


@dataclass(frozen=True)
class AiSandboxRunHistorySnapshot:
    snapshot_id: str
    run_id: str
    state_fingerprint: str
    report_id: str
    checkpoint_reason: str
    created_at_label: str | None = None
    metadata: Mapping[str, str] | None = None
    not_canonical_session_snapshot: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "snapshot_id": self.snapshot_id,
            "run_id": self.run_id,
            "state_fingerprint": self.state_fingerprint,
            "report_id": self.report_id,
            "created_at_label": self.created_at_label,
            "checkpoint_reason": self.checkpoint_reason,
            "metadata": dict(self.metadata or {}),
            "not_canonical_session_snapshot": self.not_canonical_session_snapshot,
        }


@dataclass(frozen=True)
class AiSandboxPauseResumeCheckpoint:
    checkpoint_id: str
    run_id: str
    state_fingerprint: str
    round_index: int
    next_actor_id: str | None = None
    pause_reason: str = ""
    metadata: Mapping[str, str] | None = None
    not_canonical_session_snapshot: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "checkpoint_id": self.checkpoint_id,
            "run_id": self.run_id,
            "state_fingerprint": self.state_fingerprint,
            "round_index": self.round_index,
            "next_actor_id": self.next_actor_id,
            "pause_reason": self.pause_reason,
            "metadata": dict(self.metadata or {}),
            "not_canonical_session_snapshot": self.not_canonical_session_snapshot,
        }


@dataclass(frozen=True)
class AiSandboxSyntheticStateValidationViolation:
    code: AiSandboxSyntheticStateViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxSyntheticStateViolationSeverity = (
        AiSandboxSyntheticStateViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxSyntheticStateValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxSyntheticStateValidationViolation, ...]
    warnings: tuple[AiSandboxSyntheticStateValidationViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None
    policy_decision: str = "reject"

    @property
    def errors(self) -> tuple[AiSandboxSyntheticStateValidationViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
            "policy_decision": self.policy_decision,
        }


class AiSandboxSyntheticStatePolicy:
    def validate_state(
        self,
        state: AiSandboxSyntheticSandboxState,
    ) -> AiSandboxSyntheticStateValidationResult:
        errors: list[AiSandboxSyntheticStateValidationViolation] = []
        _validate_state_required_fields(state, errors)
        actor_ids = _validate_actor_states(state, errors)
        event_ids = _validate_timeline_events(state, actor_ids, errors)
        _validate_memory_entries(state, event_ids, errors)
        _validate_proposed_consequences(state, event_ids, errors)
        _validate_clue_exposures(state, actor_ids, errors)
        _validate_state_authority_flags(state, errors)
        _validate_forbidden_markers(_state_marker_fields(state), errors)
        if errors:
            return AiSandboxSyntheticStateValidationResult(
                is_valid=False,
                violations=tuple(errors),
                sanitized_metadata=_sanitized_metadata(state.metadata or {}),
                policy_decision="reject",
            )
        return AiSandboxSyntheticStateValidationResult(
            is_valid=True,
            violations=(),
            sanitized_metadata=_sanitized_metadata(state.metadata or {}),
            policy_decision="allow_synthetic_state_contract",
        )

    def validate_timeline_event(
        self,
        event: AiSandboxSyntheticTimelineEvent,
        state: AiSandboxSyntheticSandboxState | None = None,
    ) -> AiSandboxSyntheticStateValidationResult:
        errors: list[AiSandboxSyntheticStateValidationViolation] = []
        if event.canonical_state_mutated:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.CANONICAL_STATE_MUTATION_REJECTED,
                    "Synthetic timeline events cannot mutate canonical state.",
                    "canonical_state_mutated",
                )
            )
        if not event.not_authoritative:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.NOT_AUTHORITATIVE_REQUIRED,
                    "Synthetic timeline events must be not_authoritative=True.",
                    "not_authoritative",
                )
            )
        if state is not None:
            actor_ids = {actor.actor_id for actor in state.actor_states}
            _validate_single_timeline_event(event, actor_ids, errors)
        _validate_forbidden_markers(_timeline_event_marker_fields(event), errors)
        return _validation_result(errors)

    def compute_state_fingerprint(self, state: AiSandboxSyntheticSandboxState) -> str:
        return stable_fingerprint(_state_payload_for_fingerprint(state))

    def to_observer_report_snapshot(
        self,
        state: AiSandboxSyntheticSandboxState,
    ) -> AiSandboxObserverReportSnapshot:
        state_fingerprint = state.state_fingerprint or self.compute_state_fingerprint(state)
        timeline_event_ids = tuple(event.event_id for event in state.timeline_events)
        return AiSandboxObserverReportSnapshot(
            report_id=f"observer-report-{state.run_id}-{state.round_index}",
            run_id=state.run_id,
            state_fingerprint=state_fingerprint,
            round_index=state.round_index,
            public_summary_fingerprint=stable_fingerprint(
                {
                    "run_id": state.run_id,
                    "state_fingerprint": state_fingerprint,
                    "timeline_event_ids": list(timeline_event_ids),
                    "stop_reason": state.stop_reason.value if state.stop_reason else None,
                }
            ),
            timeline_event_ids=timeline_event_ids,
            stop_reason=state.stop_reason,
            metadata={"source": "synthetic_state_contract"},
            not_authoritative=True,
        )

    def to_run_history_snapshot(
        self,
        state: AiSandboxSyntheticSandboxState,
        report: AiSandboxObserverReportSnapshot,
    ) -> AiSandboxRunHistorySnapshot:
        return AiSandboxRunHistorySnapshot(
            snapshot_id=f"run-history-{state.run_id}-{state.round_index}",
            run_id=state.run_id,
            state_fingerprint=report.state_fingerprint,
            report_id=report.report_id,
            checkpoint_reason=state.stop_reason.value if state.stop_reason else "round_snapshot",
            metadata={"source": "synthetic_state_contract"},
            not_canonical_session_snapshot=True,
        )


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate_state_required_fields(
    state: AiSandboxSyntheticSandboxState,
    errors: list[AiSandboxSyntheticStateValidationViolation],
) -> None:
    if not state.sandbox_state_id:
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.MISSING_SANDBOX_STATE_ID,
                "sandbox_state_id is required.",
                "sandbox_state_id",
            )
        )
    if not state.run_id:
        errors.append(_error(AiSandboxSyntheticStateViolationCode.MISSING_RUN_ID, "run_id is required.", "run_id"))
    if not state.scenario_id:
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.MISSING_SCENARIO_ID,
                "scenario_id is required.",
                "scenario_id",
            )
        )
    if not state.party_id:
        errors.append(_error(AiSandboxSyntheticStateViolationCode.MISSING_PARTY_ID, "party_id is required.", "party_id"))
    if state.round_index < 0:
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.INVALID_ROUND_INDEX,
                "round_index must be greater than or equal to zero.",
                "round_index",
            )
        )


def _validate_actor_states(
    state: AiSandboxSyntheticSandboxState,
    errors: list[AiSandboxSyntheticStateValidationViolation],
) -> set[str]:
    keepers = [actor for actor in state.actor_states if actor.role == AiSandboxActorRole.KEEPER]
    players = [actor for actor in state.actor_states if actor.role == AiSandboxActorRole.PLAYER]
    if len(keepers) != 1:
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.INVALID_KP_COUNT,
                "Synthetic state requires exactly one KP actor state.",
                "actor_states",
            )
        )
    if len(players) < MIN_SYNTHETIC_PLAYER_ACTORS or len(players) > MAX_SYNTHETIC_PLAYER_ACTORS:
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.INVALID_PL_COUNT,
                "Synthetic state requires 2-4 PL actor states.",
                "actor_states",
            )
        )
    actor_ids: set[str] = set()
    for actor in state.actor_states:
        if actor.actor_id in actor_ids:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.DUPLICATE_ACTOR_ID,
                    "Actor ids must be unique.",
                    "actor_states",
                )
            )
        actor_ids.add(actor.actor_id)
    return actor_ids


def _validate_timeline_events(
    state: AiSandboxSyntheticSandboxState,
    actor_ids: set[str],
    errors: list[AiSandboxSyntheticStateValidationViolation],
) -> set[str]:
    event_ids: set[str] = set()
    for event in state.timeline_events:
        if event.event_id in event_ids:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.DUPLICATE_TIMELINE_EVENT_ID,
                    "Timeline event ids must be unique.",
                    "timeline_events",
                )
            )
        event_ids.add(event.event_id)
        _validate_single_timeline_event(event, actor_ids, errors)
    return event_ids


def _validate_single_timeline_event(
    event: AiSandboxSyntheticTimelineEvent,
    actor_ids: set[str],
    errors: list[AiSandboxSyntheticStateValidationViolation],
) -> None:
    if (
        event.event_kind != AiSandboxSyntheticEventKind.SYSTEM_STOP
        and event.actor_id not in actor_ids
    ):
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.UNKNOWN_EVENT_ACTOR,
                "Timeline event actor_id must refer to a known actor.",
                f"timeline_events.{event.event_id}.actor_id",
            )
        )
    for actor_id in event.affected_actor_ids:
        if actor_id not in actor_ids:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.UNKNOWN_AFFECTED_ACTOR,
                    "Affected actor ids must refer to known actors.",
                    f"timeline_events.{event.event_id}.affected_actor_ids",
                )
            )
    if event.canonical_state_mutated:
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.CANONICAL_STATE_MUTATION_REJECTED,
                "Timeline events cannot set canonical_state_mutated=True.",
                f"timeline_events.{event.event_id}.canonical_state_mutated",
            )
        )
    if not event.not_authoritative:
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.NOT_AUTHORITATIVE_REQUIRED,
                "Timeline events must be not_authoritative=True.",
                f"timeline_events.{event.event_id}.not_authoritative",
            )
        )


def _validate_memory_entries(
    state: AiSandboxSyntheticSandboxState,
    event_ids: set[str],
    errors: list[AiSandboxSyntheticStateValidationViolation],
) -> None:
    memory_ids: set[str] = set()
    for memory in state.memory_entries:
        if memory.memory_id in memory_ids:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.DUPLICATE_MEMORY_ID,
                    "Synthetic memory ids must be unique.",
                    "memory_entries",
                )
            )
        memory_ids.add(memory.memory_id)
        for event_id in memory.source_event_ids:
            if event_id not in event_ids:
                errors.append(
                    _error(
                        AiSandboxSyntheticStateViolationCode.UNKNOWN_MEMORY_SOURCE_EVENT,
                        "Synthetic memory source_event_ids must refer to timeline events.",
                        f"memory_entries.{memory.memory_id}.source_event_ids",
                    )
                )
        if not memory.not_authoritative:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.NOT_AUTHORITATIVE_REQUIRED,
                    "Synthetic memory entries must be not_authoritative=True.",
                    f"memory_entries.{memory.memory_id}.not_authoritative",
                )
            )


def _validate_proposed_consequences(
    state: AiSandboxSyntheticSandboxState,
    event_ids: set[str],
    errors: list[AiSandboxSyntheticStateValidationViolation],
) -> None:
    for consequence in state.proposed_consequences:
        if consequence.source_event_id not in event_ids:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.UNKNOWN_CONSEQUENCE_SOURCE_EVENT,
                    "Proposed consequence source_event_id must refer to a timeline event.",
                    f"proposed_consequences.{consequence.consequence_id}.source_event_id",
                )
            )
        if not consequence.not_authoritative:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.NOT_AUTHORITATIVE_REQUIRED,
                    "Proposed consequences must be not_authoritative=True.",
                    f"proposed_consequences.{consequence.consequence_id}.not_authoritative",
                )
            )
        if not consequence.requires_review_for_handoff:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.REVIEW_HANDOFF_REQUIRED,
                    "Proposed consequences require human review for handoff.",
                    f"proposed_consequences.{consequence.consequence_id}.requires_review_for_handoff",
                )
            )


def _validate_clue_exposures(
    state: AiSandboxSyntheticSandboxState,
    actor_ids: set[str],
    errors: list[AiSandboxSyntheticStateValidationViolation],
) -> None:
    clue_ids: set[str] = set()
    player_actor_ids = {
        actor.actor_id for actor in state.actor_states if actor.role == AiSandboxActorRole.PLAYER
    }
    for clue in state.clue_exposures:
        if clue.clue_id in clue_ids:
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.DUPLICATE_CLUE_EXPOSURE_ID,
                    "Clue exposure clue ids must be unique.",
                    "clue_exposures",
                )
            )
        clue_ids.add(clue.clue_id)
        for actor_id in clue.visible_to_actor_ids:
            if actor_id not in actor_ids:
                errors.append(
                    _error(
                        AiSandboxSyntheticStateViolationCode.UNKNOWN_CLUE_VISIBLE_ACTOR,
                        "Clue visible_to_actor_ids must refer to known actors.",
                        f"clue_exposures.{clue.clue_id}.visible_to_actor_ids",
                    )
                )
        if (
            clue.visibility in {AiSandboxSyntheticVisibility.HIDDEN, AiSandboxSyntheticVisibility.KP_ONLY}
            and clue.exposure_state
            not in {
                AiSandboxSyntheticClueExposureState.REVEALED,
                AiSandboxSyntheticClueExposureState.SHARED_DISCOVERY,
            }
            and set(clue.visible_to_actor_ids) & player_actor_ids
        ):
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.SECRET_CLUE_VISIBILITY_VIOLATION,
                    "Hidden or KP-only clue exposure cannot be visible to PL actors before reveal.",
                    f"clue_exposures.{clue.clue_id}.visible_to_actor_ids",
                )
            )


def _validate_state_authority_flags(
    state: AiSandboxSyntheticSandboxState,
    errors: list[AiSandboxSyntheticStateValidationViolation],
) -> None:
    if state.canonical_state_mutated:
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.CANONICAL_STATE_MUTATION_REJECTED,
                "Synthetic state cannot set canonical_state_mutated=True.",
                "canonical_state_mutated",
            )
        )
    if not state.not_authoritative:
        errors.append(
            _error(
                AiSandboxSyntheticStateViolationCode.NOT_AUTHORITATIVE_REQUIRED,
                "Synthetic state must be not_authoritative=True.",
                "not_authoritative",
            )
        )


def _state_marker_fields(state: AiSandboxSyntheticSandboxState) -> list[tuple[str, str]]:
    fields: list[tuple[str, str]] = [
        ("sandbox_state_id", state.sandbox_state_id),
        ("run_id", state.run_id),
        ("scenario_id", state.scenario_id),
        ("party_id", state.party_id),
    ]
    fields.extend(_metadata_fields("metadata", state.metadata or {}))
    for actor in state.actor_states:
        fields.append(("actor.display_name", actor.display_name))
        fields.extend(_metadata_fields("actor.metadata", actor.metadata or {}))
    for clue in state.clue_exposures:
        fields.append(("clue.clue_id", clue.clue_id))
        fields.extend(_metadata_fields("clue.metadata", clue.metadata or {}))
    for event in state.timeline_events:
        fields.extend(_timeline_event_marker_fields(event))
    for memory in state.memory_entries:
        fields.append(("memory.memory_id", memory.memory_id))
        fields.extend(_metadata_fields("memory.metadata", memory.metadata or {}))
    for consequence in state.proposed_consequences:
        fields.append(("consequence.consequence_id", consequence.consequence_id))
        fields.extend(_metadata_fields("consequence.metadata", consequence.metadata or {}))
    return fields


def _timeline_event_marker_fields(
    event: AiSandboxSyntheticTimelineEvent,
) -> list[tuple[str, str]]:
    return [
        ("timeline.event_id", event.event_id),
        ("timeline.actor_id", event.actor_id or ""),
        *_metadata_fields("timeline.metadata", event.metadata or {}),
    ]


def _validate_forbidden_markers(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxSyntheticStateValidationViolation],
) -> None:
    for field, value in fields:
        lowered = value.lower()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.RAW_MARKER_REJECTED,
                    "Synthetic state fields cannot contain raw context/provider/model/session markers.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.SECRET_MARKER_REJECTED,
                    "Synthetic state fields cannot contain private or secret markers.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Synthetic state fields cannot request authoritative mutation.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
                    "Synthetic state fields cannot request review enqueue, approve, or table-loop.",
                    field,
                )
            )
        if _contains_production_db_marker(lowered):
            errors.append(
                _error(
                    AiSandboxSyntheticStateViolationCode.PRODUCTION_DB_MARKER_REJECTED,
                    "Production DB paths are forbidden.",
                    field,
                )
            )


def _state_payload_for_fingerprint(state: AiSandboxSyntheticSandboxState) -> JsonObject:
    payload = state.to_payload()
    payload["state_fingerprint"] = ""
    return payload


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> list[tuple[str, str]]:
    return [(f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items()]


def _sanitized_metadata(metadata: Mapping[str, str]) -> Mapping[str, str]:
    return {
        key: value
        for key, value in metadata.items()
        if not _unsafe_metadata_text(f"{key} {value}".lower())
    }


def _unsafe_metadata_text(value: str) -> bool:
    return (
        _contains_raw_marker(value)
        or _contains_secret_marker(value)
        or _contains_authoritative_marker(value)
        or _contains_review_or_table_loop_marker(value)
        or _contains_production_db_marker(value)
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
        marker.lower() in value
        for marker in (
            "AI_PLAYER_SECRET_MARKER",
            "private_notes",
            "secret_state_refs",
            "kp-only truth",
            "hidden clue body",
        )
    )


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "authoritative_apply",
            "canonical mutation",
            "canonical snapshot",
            "canonical_state_mutated=true",
            "mutate_state",
            "autonomous campaign",
            "production ai enabled",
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
    normalized = value.replace("\\", "/")
    return "data/coc_runner.db" in normalized


def _validation_result(
    errors: Sequence[AiSandboxSyntheticStateValidationViolation],
) -> AiSandboxSyntheticStateValidationResult:
    if errors:
        return AiSandboxSyntheticStateValidationResult(
            is_valid=False,
            violations=tuple(errors),
            policy_decision="reject",
        )
    return AiSandboxSyntheticStateValidationResult(
        is_valid=True,
        violations=(),
        policy_decision="allow_synthetic_state_contract",
    )


def _coerce_actor_role(value: AiSandboxActorRole | str) -> AiSandboxActorRole:
    return value if isinstance(value, AiSandboxActorRole) else AiSandboxActorRole(str(value))


def _coerce_event_kind(
    value: AiSandboxSyntheticEventKind | str,
) -> AiSandboxSyntheticEventKind:
    return value if isinstance(value, AiSandboxSyntheticEventKind) else AiSandboxSyntheticEventKind(str(value))


def _coerce_visibility(
    value: AiSandboxSyntheticVisibility | str,
) -> AiSandboxSyntheticVisibility:
    return value if isinstance(value, AiSandboxSyntheticVisibility) else AiSandboxSyntheticVisibility(str(value))


def _coerce_exposure_state(
    value: AiSandboxSyntheticClueExposureState | str,
) -> AiSandboxSyntheticClueExposureState:
    return value if isinstance(value, AiSandboxSyntheticClueExposureState) else AiSandboxSyntheticClueExposureState(str(value))


def _coerce_stop_reason(
    value: AiSandboxFullAutoStopReason | str | None,
) -> AiSandboxFullAutoStopReason | None:
    if value is None:
        return None
    return value if isinstance(value, AiSandboxFullAutoStopReason) else AiSandboxFullAutoStopReason(str(value))


def _normalize_required_text(
    value: Any,
    max_length: int = MAX_SYNTHETIC_STATE_LABEL_LENGTH,
) -> str:
    return str(value or "").strip()[:max_length]


def _normalize_optional_text(
    value: Any,
    max_length: int = MAX_SYNTHETIC_STATE_LABEL_LENGTH,
) -> str | None:
    normalized = str(value).strip()[:max_length] if value is not None else ""
    return normalized or None


def _normalize_text_tuple(
    values: Sequence[Any],
    max_length: int = MAX_SYNTHETIC_STATE_LABEL_LENGTH,
) -> tuple[str, ...]:
    return tuple(
        normalized
        for normalized in (
            _normalize_required_text(value, max_length) for value in values
        )
        if normalized
    )


def _normalize_metadata(metadata: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for key, value in list(metadata.items())[:MAX_SYNTHETIC_STATE_METADATA_ITEMS]:
        normalized_key = str(key).strip()[:MAX_SYNTHETIC_STATE_LABEL_LENGTH]
        if not normalized_key:
            continue
        normalized[normalized_key] = str(value).strip()[
            :MAX_SYNTHETIC_STATE_METADATA_VALUE_LENGTH
        ]
    return normalized


def _error(
    code: AiSandboxSyntheticStateViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxSyntheticStateValidationViolation:
    return AiSandboxSyntheticStateValidationViolation(
        code=code,
        message=message,
        field=field,
    )
