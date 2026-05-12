from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_runner_contract import (
    AiSandboxActorPlan,
    AiSandboxActorRole,
)


JsonObject = dict[str, Any]

MAX_SHADOW_PREVIEW_LABEL_LENGTH = 160
MAX_SHADOW_PREVIEW_TEXT_LENGTH = 320
MAX_SHADOW_PREVIEW_METADATA_ITEMS = 12
MAX_SHADOW_PREVIEW_METADATA_VALUE_LENGTH = 240
MAX_SHADOW_PREVIEW_PLAYERS = 4
MAX_SHADOW_PREVIEW_ROUNDS = 5
DEFAULT_SHADOW_MEMORY_BUDGET = 24


class AiSandboxShadowPreviewMode(StrEnum):
    MULTI_ROUND_SHADOW_PREVIEW = "multi_round_shadow_preview"


class AiSandboxShadowPreviewStopReason(StrEnum):
    NONE = "none"
    MANUAL_REVIEW_REQUIRED = "manual_review_required"
    SAFETY_STOP = "safety_stop"
    PROVIDER_ERROR = "provider_error"
    VALIDATION_REJECTED = "validation_rejected"
    VISIBLE_SUMMARY_STALE = "visible_summary_stale"
    STATE_VERSION_MISMATCH = "state_version_mismatch"
    ACTOR_MISSING = "actor_missing"
    MAX_ROUNDS_REACHED = "max_rounds_reached"
    REPEATED_ACTION_LOOP = "repeated_action_loop"
    SECRET_BOUNDARY_VIOLATION = "secret_boundary_violation"
    COMBAT_OR_SAN_REQUIRED = "combat_or_san_required"
    SHADOW_MEMORY_BUDGET_EXHAUSTED = "shadow_memory_budget_exhausted"
    DRIFT_WARNING_NOT_ACKNOWLEDGED = "drift_warning_not_acknowledged"
    HUMAN_PAUSE = "human_pause"
    SCENARIO_COMPLETE_CANDIDATE = "scenario_complete_candidate"


class AiSandboxShadowPreviewWarning(StrEnum):
    SHADOW_PREVIEW_NOT_AUTHORITATIVE = "shadow_preview_not_authoritative"
    CANONICAL_STATE_NOT_MUTATED = "canonical_state_not_mutated"
    SYNTHETIC_MEMORY_MAY_DRIFT = "synthetic_memory_may_drift"
    REVIEW_REQUIRED_FOR_PROGRESSION = "review_required_for_progression"
    COMBAT_OR_SAN_NOT_RESOLVED = "combat_or_san_not_resolved"


class AiSandboxShadowMemoryVisibility(StrEnum):
    PUBLIC = "public"
    KEEPER_ONLY = "keeper_only"
    ACTOR_PRIVATE = "actor_private"
    SYSTEM = "system"


class AiSandboxShadowDriftRisk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class AiSandboxShadowViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxShadowPreviewViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxShadowViolationSeverity = AiSandboxShadowViolationSeverity.ERROR

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxShadowPreviewValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxShadowPreviewViolation, ...]
    warnings: tuple[AiSandboxShadowPreviewViolation, ...]
    policy_decision: str

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxShadowMemoryEntry:
    entry_id: str
    round_index: int
    actor_id: str | None
    role: AiSandboxActorRole
    summary: str
    action_label: str
    visibility: AiSandboxShadowMemoryVisibility
    source_proposal_fingerprint: str | None = None
    source_visible_summary_fingerprint: str | None = None
    drift_risk: AiSandboxShadowDriftRisk = AiSandboxShadowDriftRisk.MEDIUM
    not_authoritative: bool = True
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        entry_id: str,
        round_index: int,
        role: AiSandboxActorRole | str,
        summary: str,
        action_label: str = "",
        visibility: AiSandboxShadowMemoryVisibility | str = (
            AiSandboxShadowMemoryVisibility.PUBLIC
        ),
        actor_id: str | None = None,
        source_proposal_fingerprint: str | None = None,
        source_visible_summary_fingerprint: str | None = None,
        drift_risk: AiSandboxShadowDriftRisk | str = AiSandboxShadowDriftRisk.MEDIUM,
        not_authoritative: bool = True,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxShadowMemoryEntry":
        return cls(
            entry_id=_normalize_required_text(entry_id, MAX_SHADOW_PREVIEW_LABEL_LENGTH),
            round_index=int(round_index),
            actor_id=_normalize_optional_text(actor_id, MAX_SHADOW_PREVIEW_LABEL_LENGTH),
            role=_coerce_actor_role(role),
            summary=_normalize_required_text(summary, MAX_SHADOW_PREVIEW_TEXT_LENGTH),
            action_label=_normalize_optional_text(
                action_label,
                MAX_SHADOW_PREVIEW_LABEL_LENGTH,
            )
            or "",
            visibility=_coerce_visibility(visibility),
            source_proposal_fingerprint=_normalize_optional_text(
                source_proposal_fingerprint,
                MAX_SHADOW_PREVIEW_LABEL_LENGTH,
            ),
            source_visible_summary_fingerprint=_normalize_optional_text(
                source_visible_summary_fingerprint,
                MAX_SHADOW_PREVIEW_LABEL_LENGTH,
            ),
            drift_risk=_coerce_drift_risk(drift_risk),
            not_authoritative=bool(not_authoritative),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "entry_id": self.entry_id,
            "round_index": self.round_index,
            "actor_id": self.actor_id,
            "role": self.role.value,
            "summary": self.summary,
            "action_label": self.action_label,
            "visibility": self.visibility.value,
            "source_proposal_fingerprint": self.source_proposal_fingerprint,
            "source_visible_summary_fingerprint": self.source_visible_summary_fingerprint,
            "drift_risk": self.drift_risk.value,
            "not_authoritative": self.not_authoritative,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxShadowRoundState:
    round_index: int
    base_state_version: int
    memory_entries: tuple[AiSandboxShadowMemoryEntry, ...]
    stop_reason: AiSandboxShadowPreviewStopReason | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "base_state_version": self.base_state_version,
            "memory_entries": [entry.to_payload() for entry in self.memory_entries],
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxShadowRoundPlan:
    round_index: int
    base_state_version: int
    actors_in_order: tuple[AiSandboxActorPlan, ...]
    memory_budget_remaining: int
    expected_stop_reason: AiSandboxShadowPreviewStopReason
    drift_risk_level: AiSandboxShadowDriftRisk
    requires_human_review: bool
    not_authoritative: bool
    shadow_preview: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "base_state_version": self.base_state_version,
            "actors_in_order": [actor.actor_id for actor in self.actors_in_order],
            "memory_budget_remaining": self.memory_budget_remaining,
            "expected_stop_reason": self.expected_stop_reason.value,
            "drift_risk_level": self.drift_risk_level.value,
            "requires_human_review": self.requires_human_review,
            "not_authoritative": self.not_authoritative,
            "shadow_preview": self.shadow_preview,
        }


@dataclass(frozen=True)
class AiSandboxShadowPreviewRequest:
    session_id: str
    scenario_title: str
    scene_label: str
    base_state_version: int
    actors: tuple[AiSandboxActorPlan, ...]
    max_rounds: int
    round_memory_budget: int = DEFAULT_SHADOW_MEMORY_BUDGET
    drift_warning_acknowledged: bool = False
    model_profile: str | None = None
    base_url: str | None = None
    output_artifact_dir: str | None = None
    created_by: str | None = None
    metadata: Mapping[str, str] | None = None
    mode: AiSandboxShadowPreviewMode = (
        AiSandboxShadowPreviewMode.MULTI_ROUND_SHADOW_PREVIEW
    )

    @classmethod
    def build(
        cls,
        *,
        session_id: str,
        scenario_title: str,
        base_state_version: int,
        actors: Sequence[AiSandboxActorPlan],
        max_rounds: int,
        scene_label: str = "",
        round_memory_budget: int = DEFAULT_SHADOW_MEMORY_BUDGET,
        drift_warning_acknowledged: bool = False,
        model_profile: str | None = None,
        base_url: str | None = None,
        output_artifact_dir: str | None = None,
        created_by: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxShadowPreviewRequest":
        return cls(
            session_id=_normalize_required_text(session_id, MAX_SHADOW_PREVIEW_LABEL_LENGTH),
            scenario_title=_normalize_required_text(
                scenario_title,
                MAX_SHADOW_PREVIEW_LABEL_LENGTH,
            ),
            scene_label=_normalize_optional_text(
                scene_label,
                MAX_SHADOW_PREVIEW_LABEL_LENGTH,
            )
            or "",
            base_state_version=int(base_state_version),
            actors=tuple(actors),
            max_rounds=int(max_rounds),
            round_memory_budget=int(round_memory_budget),
            drift_warning_acknowledged=bool(drift_warning_acknowledged),
            model_profile=_normalize_optional_text(
                model_profile,
                MAX_SHADOW_PREVIEW_LABEL_LENGTH,
            ),
            base_url=_normalize_optional_text(
                base_url,
                MAX_SHADOW_PREVIEW_METADATA_VALUE_LENGTH,
            ),
            output_artifact_dir=_normalize_optional_text(
                output_artifact_dir,
                MAX_SHADOW_PREVIEW_METADATA_VALUE_LENGTH,
            ),
            created_by=_normalize_optional_text(
                created_by,
                MAX_SHADOW_PREVIEW_LABEL_LENGTH,
            ),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "scenario_title": self.scenario_title,
            "scene_label": self.scene_label,
            "base_state_version": self.base_state_version,
            "actors": [actor.to_payload() for actor in self.actors],
            "max_rounds": self.max_rounds,
            "round_memory_budget": self.round_memory_budget,
            "drift_warning_acknowledged": self.drift_warning_acknowledged,
            "model_profile": self.model_profile,
            "base_url": self.base_url,
            "output_artifact_dir": self.output_artifact_dir,
            "created_by": self.created_by,
            "metadata": dict(self.metadata or {}),
            "mode": self.mode.value,
        }


@dataclass(frozen=True)
class AiSandboxShadowPreviewPlan:
    request: AiSandboxShadowPreviewRequest
    mode: AiSandboxShadowPreviewMode
    actors_in_order: tuple[AiSandboxActorPlan, ...]
    rounds: tuple[AiSandboxShadowRoundPlan, ...]
    stop_policy: tuple[AiSandboxShadowPreviewStopReason, ...]
    drift_warning_text: str
    warnings: tuple[AiSandboxShadowPreviewWarning, ...]
    safety_flags: tuple[str, ...]
    can_start: bool
    validation: AiSandboxShadowPreviewValidationResult
    shadow_preview: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    requires_human_review: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "request": self.request.to_payload(),
            "mode": self.mode.value,
            "actors_in_order": [actor.to_payload() for actor in self.actors_in_order],
            "rounds": [round_plan.to_payload() for round_plan in self.rounds],
            "stop_policy": [reason.value for reason in self.stop_policy],
            "drift_warning_text": self.drift_warning_text,
            "warnings": [warning.value for warning in self.warnings],
            "safety_flags": list(self.safety_flags),
            "can_start": self.can_start,
            "validation": self.validation.to_payload(),
            "shadow_preview": self.shadow_preview,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "requires_human_review": self.requires_human_review,
        }


class AiSandboxShadowMemoryPolicy:
    def validate_entry(
        self,
        entry: AiSandboxShadowMemoryEntry,
    ) -> AiSandboxShadowPreviewValidationResult:
        errors: list[AiSandboxShadowPreviewViolation] = []
        if not entry.entry_id:
            errors.append(_error("missing_entry_id", "entry_id is required.", "entry_id"))
        if entry.round_index < 1:
            errors.append(
                _error(
                    "invalid_round_index",
                    "round_index must be greater than or equal to one.",
                    "round_index",
                )
            )
        if not entry.not_authoritative:
            errors.append(
                _error(
                    "authoritative_memory_forbidden",
                    "Shadow memory entries must be not_authoritative=True.",
                    "not_authoritative",
                )
            )
        _validate_text_markers(
            fields={
                "summary": entry.summary,
                "action_label": entry.action_label,
                "source_proposal_fingerprint": entry.source_proposal_fingerprint or "",
                "source_visible_summary_fingerprint": (
                    entry.source_visible_summary_fingerprint or ""
                ),
                **{
                    f"metadata.{key}": value
                    for key, value in (entry.metadata or {}).items()
                },
            },
            errors=errors,
            public_visible=entry.visibility == AiSandboxShadowMemoryVisibility.PUBLIC,
        )
        return _validation_result(errors)


class AiSandboxShadowPreviewPolicy:
    def __init__(
        self,
        *,
        memory_policy: AiSandboxShadowMemoryPolicy | None = None,
    ) -> None:
        self._memory_policy = memory_policy or AiSandboxShadowMemoryPolicy()

    def validate_request(
        self,
        request: AiSandboxShadowPreviewRequest,
    ) -> AiSandboxShadowPreviewValidationResult:
        errors: list[AiSandboxShadowPreviewViolation] = []
        _validate_required_request_fields(request, errors)
        _validate_round_policy(request, errors)
        _validate_actor_policy(request, errors)
        _validate_base_url(request, errors)
        _validate_output_artifact_dir(request, errors)
        _validate_text_markers(
            fields={
                "session_id": request.session_id,
                "scenario_title": request.scenario_title,
                "scene_label": request.scene_label,
                "model_profile": request.model_profile or "",
                "created_by": request.created_by or "",
                **{
                    f"metadata.{key}": value
                    for key, value in (request.metadata or {}).items()
                },
            },
            errors=errors,
            public_visible=True,
        )
        return _validation_result(errors)

    def validate_memory_entry(
        self,
        entry: AiSandboxShadowMemoryEntry,
    ) -> AiSandboxShadowPreviewValidationResult:
        return self._memory_policy.validate_entry(entry)

    def build_plan(
        self,
        request: AiSandboxShadowPreviewRequest,
    ) -> AiSandboxShadowPreviewPlan:
        validation = self.validate_request(request)
        actors_in_order = tuple(sorted(request.actors, key=lambda actor: actor.order))
        rounds = (
            _round_plans_for(request, actors_in_order)
            if validation.is_valid
            else ()
        )
        return AiSandboxShadowPreviewPlan(
            request=request,
            mode=AiSandboxShadowPreviewMode.MULTI_ROUND_SHADOW_PREVIEW,
            actors_in_order=actors_in_order,
            rounds=rounds,
            stop_policy=_stop_policy(),
            drift_warning_text=(
                "Multi-round shadow preview is not authoritative. It reuses the "
                "same canonical base state and synthetic memory may drift until "
                "human review advances real state."
            ),
            warnings=(
                AiSandboxShadowPreviewWarning.SHADOW_PREVIEW_NOT_AUTHORITATIVE,
                AiSandboxShadowPreviewWarning.CANONICAL_STATE_NOT_MUTATED,
                AiSandboxShadowPreviewWarning.SYNTHETIC_MEMORY_MAY_DRIFT,
                AiSandboxShadowPreviewWarning.REVIEW_REQUIRED_FOR_PROGRESSION,
                AiSandboxShadowPreviewWarning.COMBAT_OR_SAN_NOT_RESOLVED,
            ),
            safety_flags=tuple(error.code for error in validation.errors),
            can_start=validation.is_valid,
            validation=validation,
        )


def _validate_required_request_fields(
    request: AiSandboxShadowPreviewRequest,
    errors: list[AiSandboxShadowPreviewViolation],
) -> None:
    if not request.session_id:
        errors.append(_error("missing_session_id", "session_id is required.", "session_id"))
    if request.base_state_version < 0:
        errors.append(
            _error(
                "invalid_base_state_version",
                "base_state_version must be greater than or equal to zero.",
                "base_state_version",
            )
        )


def _validate_round_policy(
    request: AiSandboxShadowPreviewRequest,
    errors: list[AiSandboxShadowPreviewViolation],
) -> None:
    if request.max_rounds <= 0:
        errors.append(
            _error("invalid_max_rounds", "max_rounds must be greater than zero.", "max_rounds")
        )
    if request.max_rounds > MAX_SHADOW_PREVIEW_ROUNDS:
        errors.append(
            _error(
                "max_rounds_exceeds_cap",
                f"max_rounds must be <= {MAX_SHADOW_PREVIEW_ROUNDS}.",
                "max_rounds",
            )
        )
    if request.round_memory_budget < 0:
        errors.append(
            _error(
                "invalid_round_memory_budget",
                "round_memory_budget cannot be negative.",
                "round_memory_budget",
            )
        )
    if not request.drift_warning_acknowledged:
        errors.append(
            _error(
                "drift_warning_not_acknowledged",
                "Shadow preview requires explicit drift_warning_acknowledged=True.",
                "drift_warning_acknowledged",
            )
        )


def _validate_actor_policy(
    request: AiSandboxShadowPreviewRequest,
    errors: list[AiSandboxShadowPreviewViolation],
) -> None:
    keepers = [actor for actor in request.actors if actor.role == AiSandboxActorRole.KEEPER]
    players = [actor for actor in request.actors if actor.role == AiSandboxActorRole.PLAYER]
    if len(keepers) != 1:
        errors.append(_error("missing_keeper", "Exactly one keeper actor is required.", "actors"))
    if len(players) < 1:
        errors.append(_error("actor_missing", "At least one player actor is required.", "actors"))
    if len(players) > MAX_SHADOW_PREVIEW_PLAYERS:
        errors.append(
            _error(
                "too_many_players",
                f"Player count must be <= {MAX_SHADOW_PREVIEW_PLAYERS}.",
                "actors",
            )
        )
    seen_actor_ids: set[str] = set()
    seen_orders: set[int] = set()
    for actor in request.actors:
        if not actor.actor_id:
            errors.append(_error("actor_missing", "actor_id is required.", "actors"))
        if actor.actor_id in seen_actor_ids:
            errors.append(_error("duplicate_actor_id", "Actor ids must be unique.", "actors"))
        seen_actor_ids.add(actor.actor_id)
        if actor.order in seen_orders:
            errors.append(
                _error("duplicate_actor_order", "Actor orders must be unique.", "actors")
            )
        seen_orders.add(actor.order)
        _validate_text_markers(
            fields={
                "actor.display_name": actor.display_name,
                "actor.model_profile": actor.model_profile or "",
                **{
                    f"actor.metadata.{key}": value
                    for key, value in (actor.metadata or {}).items()
                },
            },
            errors=errors,
            public_visible=True,
        )


def _validate_base_url(
    request: AiSandboxShadowPreviewRequest,
    errors: list[AiSandboxShadowPreviewViolation],
) -> None:
    if not request.base_url:
        return
    parsed = urlparse(request.base_url)
    if parsed.scheme not in {"http", "https"}:
        errors.append(_error("invalid_base_url", "base_url must be HTTP(S).", "base_url"))
        return
    host = (parsed.hostname or "").lower()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        errors.append(
            _error(
                "invalid_base_url",
                "base_url must point to localhost for shadow preview contracts.",
                "base_url",
            )
        )


def _validate_output_artifact_dir(
    request: AiSandboxShadowPreviewRequest,
    errors: list[AiSandboxShadowPreviewViolation],
) -> None:
    if not request.output_artifact_dir:
        return
    normalized = request.output_artifact_dir.replace("\\", "/")
    if normalized.startswith("/") or ":" in normalized:
        errors.append(
            _error(
                "invalid_output_artifact_dir",
                "output_artifact_dir must be relative and under build-artifacts.",
                "output_artifact_dir",
            )
        )
        return
    if not normalized.startswith("build-artifacts/"):
        errors.append(
            _error(
                "invalid_output_artifact_dir",
                "output_artifact_dir must be under build-artifacts.",
                "output_artifact_dir",
            )
        )


def _validate_text_markers(
    *,
    fields: Mapping[str, str],
    errors: list[AiSandboxShadowPreviewViolation],
    public_visible: bool,
) -> None:
    for field, value in fields.items():
        lowered = value.casefold()
        if _contains_direct_marker(lowered):
            errors.append(
                _error(
                    "direct_execution_marker_rejected",
                    "Shadow preview contracts cannot contain direct execution markers.",
                    field,
                )
            )
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    "raw_marker_rejected",
                    "Shadow preview contracts cannot contain raw context/model/provider markers.",
                    field,
                )
            )
        if public_visible and _contains_public_secret_marker(lowered):
            errors.append(
                _error(
                    "secret_marker_rejected",
                    "Public shadow preview text cannot contain KP-only or secret markers.",
                    field,
                )
            )
        if "auto_approve" in lowered or "auto approve" in lowered:
            errors.append(
                _error(
                    "auto_approve_rejected",
                    "Shadow preview contracts cannot request auto approval.",
                    field,
                )
            )


def _round_plans_for(
    request: AiSandboxShadowPreviewRequest,
    actors_in_order: tuple[AiSandboxActorPlan, ...],
) -> tuple[AiSandboxShadowRoundPlan, ...]:
    return tuple(
        AiSandboxShadowRoundPlan(
            round_index=round_index,
            base_state_version=request.base_state_version,
            actors_in_order=actors_in_order,
            memory_budget_remaining=max(
                0,
                request.round_memory_budget - (round_index - 1) * len(actors_in_order),
            ),
            expected_stop_reason=AiSandboxShadowPreviewStopReason.MAX_ROUNDS_REACHED,
            drift_risk_level=(
                AiSandboxShadowDriftRisk.LOW
                if round_index == 1
                else AiSandboxShadowDriftRisk.MEDIUM
                if round_index < request.max_rounds
                else AiSandboxShadowDriftRisk.HIGH
            ),
            requires_human_review=True,
            not_authoritative=True,
            shadow_preview=True,
        )
        for round_index in range(1, request.max_rounds + 1)
    )


def _stop_policy() -> tuple[AiSandboxShadowPreviewStopReason, ...]:
    return (
        AiSandboxShadowPreviewStopReason.SAFETY_STOP,
        AiSandboxShadowPreviewStopReason.PROVIDER_ERROR,
        AiSandboxShadowPreviewStopReason.VALIDATION_REJECTED,
        AiSandboxShadowPreviewStopReason.VISIBLE_SUMMARY_STALE,
        AiSandboxShadowPreviewStopReason.STATE_VERSION_MISMATCH,
        AiSandboxShadowPreviewStopReason.ACTOR_MISSING,
        AiSandboxShadowPreviewStopReason.MAX_ROUNDS_REACHED,
        AiSandboxShadowPreviewStopReason.REPEATED_ACTION_LOOP,
        AiSandboxShadowPreviewStopReason.SECRET_BOUNDARY_VIOLATION,
        AiSandboxShadowPreviewStopReason.COMBAT_OR_SAN_REQUIRED,
        AiSandboxShadowPreviewStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED,
        AiSandboxShadowPreviewStopReason.DRIFT_WARNING_NOT_ACKNOWLEDGED,
        AiSandboxShadowPreviewStopReason.HUMAN_PAUSE,
        AiSandboxShadowPreviewStopReason.SCENARIO_COMPLETE_CANDIDATE,
    )


def _validation_result(
    errors: Sequence[AiSandboxShadowPreviewViolation],
) -> AiSandboxShadowPreviewValidationResult:
    if errors:
        return AiSandboxShadowPreviewValidationResult(
            is_valid=False,
            errors=tuple(errors),
            warnings=(),
            policy_decision="reject",
        )
    return AiSandboxShadowPreviewValidationResult(
        is_valid=True,
        errors=(),
        warnings=(),
        policy_decision="allow_contract",
    )


def _contains_direct_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "execute_directly",
            "authoritative_apply",
            "mutate_state",
            "approve",
            "auto_approve",
            "auto approve",
            "authoritative",
            "canonical event",
        )
    )


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw_model_output",
            "raw_provider_envelope",
        )
    )


def _contains_public_secret_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "kp_only",
            "keeper_only",
            "keeper_operator_turn_snapshot",
            "secret_state_refs",
            "private_notes",
            "ai_player_secret_marker",
            "source_index",
            "typed_relation_group",
            "coverage",
        )
    )


def _coerce_actor_role(value: AiSandboxActorRole | str) -> AiSandboxActorRole:
    if isinstance(value, AiSandboxActorRole):
        return value
    return AiSandboxActorRole(str(value))


def _coerce_visibility(
    value: AiSandboxShadowMemoryVisibility | str,
) -> AiSandboxShadowMemoryVisibility:
    if isinstance(value, AiSandboxShadowMemoryVisibility):
        return value
    return AiSandboxShadowMemoryVisibility(str(value))


def _coerce_drift_risk(value: AiSandboxShadowDriftRisk | str) -> AiSandboxShadowDriftRisk:
    if isinstance(value, AiSandboxShadowDriftRisk):
        return value
    return AiSandboxShadowDriftRisk(str(value))


def _normalize_required_text(value: Any, limit: int) -> str:
    return _normalize_optional_text(value, limit) or ""


def _normalize_optional_text(value: Any, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1].rstrip()}…"


def _normalize_metadata(value: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for raw_key, raw_value in value.items():
        key = _normalize_optional_text(raw_key, MAX_SHADOW_PREVIEW_LABEL_LENGTH)
        if not key:
            continue
        normalized[key] = _normalize_required_text(
            raw_value,
            MAX_SHADOW_PREVIEW_METADATA_VALUE_LENGTH,
        )
        if len(normalized) >= MAX_SHADOW_PREVIEW_METADATA_ITEMS:
            break
    return normalized


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxShadowPreviewViolation:
    return AiSandboxShadowPreviewViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxShadowViolationSeverity.ERROR,
    )
