from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse

from coc_runner.application.ai_provider_contracts import JsonObject


MAX_SANDBOX_RUNNER_LABEL_LENGTH = 160
MAX_SANDBOX_RUNNER_METADATA_ITEMS = 12
MAX_SANDBOX_RUNNER_METADATA_VALUE_LENGTH = 240
MAX_SANDBOX_RUNNER_PLAYERS = 4
MAX_SANDBOX_RUNNER_ROUNDS = 5


class AiSandboxRunnerMode(StrEnum):
    READ_MODEL_ONLY = "read_model_only"
    SINGLE_ROUND_LIVE_PREVIEW = "single_round_live_preview"
    MULTI_ROUND_SHADOW_PREVIEW = "multi_round_shadow_preview"
    REVIEW_GATED_SANDBOX = "review_gated_sandbox"
    AUTONOMOUS_AUTHORITATIVE = "autonomous_authoritative"


class AiSandboxRunnerStopReason(StrEnum):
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
    HUMAN_PAUSE = "human_pause"
    SCENARIO_COMPLETE_CANDIDATE = "scenario_complete_candidate"


class AiSandboxActorRole(StrEnum):
    KEEPER = "keeper"
    PLAYER = "player"


class AiSandboxRunnerViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxRunnerPolicyViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxRunnerViolationSeverity = AiSandboxRunnerViolationSeverity.ERROR

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxRunnerValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxRunnerPolicyViolation, ...]
    warnings: tuple[AiSandboxRunnerPolicyViolation, ...]
    policy_decision: str

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxActorPlan:
    actor_id: str
    display_name: str
    role: AiSandboxActorRole
    order: int
    model_profile: str | None = None
    visible_summary_enabled: bool = True
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        actor_id: str,
        role: AiSandboxActorRole | str,
        order: int,
        display_name: str | None = None,
        model_profile: str | None = None,
        visible_summary_enabled: bool = True,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxActorPlan":
        normalized_actor_id = _normalize_required_text(
            actor_id,
            MAX_SANDBOX_RUNNER_LABEL_LENGTH,
        )
        return cls(
            actor_id=normalized_actor_id,
            display_name=_normalize_required_text(
                display_name or normalized_actor_id,
                MAX_SANDBOX_RUNNER_LABEL_LENGTH,
            ),
            role=_coerce_actor_role(role),
            order=int(order),
            model_profile=_normalize_optional_text(
                model_profile,
                MAX_SANDBOX_RUNNER_LABEL_LENGTH,
            ),
            visible_summary_enabled=bool(visible_summary_enabled),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "display_name": self.display_name,
            "role": self.role.value,
            "order": self.order,
            "model_profile": self.model_profile,
            "visible_summary_enabled": self.visible_summary_enabled,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxRunRequest:
    session_id: str
    scenario_title: str
    scene_label: str
    state_version: int
    mode: AiSandboxRunnerMode
    actors: tuple[AiSandboxActorPlan, ...]
    max_rounds: int = 1
    base_url: str | None = None
    model_profile: str | None = None
    output_artifact_dir: str | None = None
    shadow_preview_acknowledged: bool = False
    review_gate_required: bool = False
    created_by: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        session_id: str,
        scenario_title: str,
        scene_label: str = "",
        state_version: int,
        mode: AiSandboxRunnerMode | str,
        actors: Sequence[AiSandboxActorPlan],
        max_rounds: int = 1,
        base_url: str | None = None,
        model_profile: str | None = None,
        output_artifact_dir: str | None = None,
        shadow_preview_acknowledged: bool = False,
        review_gate_required: bool = False,
        created_by: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxRunRequest":
        return cls(
            session_id=_normalize_required_text(session_id, MAX_SANDBOX_RUNNER_LABEL_LENGTH),
            scenario_title=_normalize_required_text(
                scenario_title,
                MAX_SANDBOX_RUNNER_LABEL_LENGTH,
            ),
            scene_label=_normalize_optional_text(
                scene_label,
                MAX_SANDBOX_RUNNER_LABEL_LENGTH,
            )
            or "",
            state_version=int(state_version),
            mode=_coerce_mode(mode),
            actors=tuple(actors),
            max_rounds=int(max_rounds),
            base_url=_normalize_optional_text(base_url, MAX_SANDBOX_RUNNER_METADATA_VALUE_LENGTH),
            model_profile=_normalize_optional_text(
                model_profile,
                MAX_SANDBOX_RUNNER_LABEL_LENGTH,
            ),
            output_artifact_dir=_normalize_optional_text(
                output_artifact_dir,
                MAX_SANDBOX_RUNNER_METADATA_VALUE_LENGTH,
            ),
            shadow_preview_acknowledged=bool(shadow_preview_acknowledged),
            review_gate_required=bool(review_gate_required),
            created_by=_normalize_optional_text(created_by, MAX_SANDBOX_RUNNER_LABEL_LENGTH),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "scenario_title": self.scenario_title,
            "scene_label": self.scene_label,
            "state_version": self.state_version,
            "mode": self.mode.value,
            "actors": [actor.to_payload() for actor in self.actors],
            "max_rounds": self.max_rounds,
            "base_url": self.base_url,
            "model_profile": self.model_profile,
            "output_artifact_dir": self.output_artifact_dir,
            "shadow_preview_acknowledged": self.shadow_preview_acknowledged,
            "review_gate_required": self.review_gate_required,
            "created_by": self.created_by,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxRoundPlan:
    round_index: int
    state_version: int
    actors_in_turn_order: tuple[AiSandboxActorPlan, ...]
    expected_stop_reason: AiSandboxRunnerStopReason
    max_turns: int
    visible_summary_required: bool
    dry_run_only: bool
    shadow_preview: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "state_version": self.state_version,
            "actors_in_turn_order": [actor.actor_id for actor in self.actors_in_turn_order],
            "expected_stop_reason": self.expected_stop_reason.value,
            "max_turns": self.max_turns,
            "visible_summary_required": self.visible_summary_required,
            "dry_run_only": self.dry_run_only,
            "shadow_preview": self.shadow_preview,
        }


@dataclass(frozen=True)
class AiSandboxRunPlan:
    request: AiSandboxRunRequest
    mode: AiSandboxRunnerMode
    actors_in_order: tuple[AiSandboxActorPlan, ...]
    planned_rounds: tuple[AiSandboxRoundPlan, ...]
    stop_policy: tuple[AiSandboxRunnerStopReason, ...]
    can_start: bool
    validation: AiSandboxRunnerValidationResult
    safety_flags: tuple[str, ...]

    def to_payload(self) -> JsonObject:
        return {
            "request": self.request.to_payload(),
            "mode": self.mode.value,
            "actors_in_order": [actor.to_payload() for actor in self.actors_in_order],
            "planned_rounds": [round_plan.to_payload() for round_plan in self.planned_rounds],
            "stop_policy": [reason.value for reason in self.stop_policy],
            "can_start": self.can_start,
            "validation": self.validation.to_payload(),
            "safety_flags": list(self.safety_flags),
        }


class AiSandboxRunnerPolicy:
    def validate_request(
        self,
        request: AiSandboxRunRequest,
    ) -> AiSandboxRunnerValidationResult:
        errors: list[AiSandboxRunnerPolicyViolation] = []
        warnings: list[AiSandboxRunnerPolicyViolation] = []
        _validate_required_request_fields(request, errors)
        _validate_mode_policy(request, errors, warnings)
        _validate_actor_policy(request, errors)
        _validate_base_url(request, errors)
        _validate_output_artifact_dir(request, errors)
        _validate_forbidden_markers(request, errors)
        if errors:
            return AiSandboxRunnerValidationResult(
                is_valid=False,
                errors=tuple(errors),
                warnings=tuple(warnings),
                policy_decision="reject",
            )
        return AiSandboxRunnerValidationResult(
            is_valid=True,
            errors=(),
            warnings=tuple(warnings),
            policy_decision="allow_contract",
        )

    def build_plan(self, request: AiSandboxRunRequest) -> AiSandboxRunPlan:
        validation = self.validate_request(request)
        actors_in_order = tuple(sorted(request.actors, key=lambda actor: actor.order))
        planned_rounds = (
            _round_plans_for(request, actors_in_order)
            if validation.is_valid
            else ()
        )
        return AiSandboxRunPlan(
            request=request,
            mode=request.mode,
            actors_in_order=actors_in_order,
            planned_rounds=planned_rounds,
            stop_policy=_stop_policy_for_mode(request.mode),
            can_start=validation.is_valid,
            validation=validation,
            safety_flags=tuple(error.code for error in validation.errors),
        )


def _validate_required_request_fields(
    request: AiSandboxRunRequest,
    errors: list[AiSandboxRunnerPolicyViolation],
) -> None:
    if not request.session_id:
        errors.append(_error("missing_session_id", "session_id is required.", "session_id"))
    if not isinstance(request.state_version, int) or isinstance(request.state_version, bool):
        errors.append(
            _error("invalid_state_version", "state_version must be an integer.", "state_version")
        )
    elif request.state_version < 0:
        errors.append(
            _error(
                "invalid_state_version",
                "state_version must be greater than or equal to zero.",
                "state_version",
            )
        )


def _validate_mode_policy(
    request: AiSandboxRunRequest,
    errors: list[AiSandboxRunnerPolicyViolation],
    warnings: list[AiSandboxRunnerPolicyViolation],
) -> None:
    if request.mode == AiSandboxRunnerMode.AUTONOMOUS_AUTHORITATIVE:
        errors.append(
            _error(
                "autonomous_authoritative_forbidden",
                "autonomous_authoritative mode is forbidden.",
                "mode",
            )
        )
        return
    if request.mode == AiSandboxRunnerMode.READ_MODEL_ONLY:
        if request.max_rounds < 0:
            errors.append(
                _error("invalid_max_rounds", "max_rounds cannot be negative.", "max_rounds")
            )
        return
    if request.max_rounds <= 0:
        errors.append(
            _error("invalid_max_rounds", "max_rounds must be greater than zero.", "max_rounds")
        )
    if request.max_rounds > MAX_SANDBOX_RUNNER_ROUNDS:
        errors.append(
            _error(
                "max_rounds_exceeds_cap",
                f"max_rounds must be <= {MAX_SANDBOX_RUNNER_ROUNDS}.",
                "max_rounds",
            )
        )
    if request.mode == AiSandboxRunnerMode.SINGLE_ROUND_LIVE_PREVIEW and request.max_rounds != 1:
        warnings.append(
            _warning(
                "single_round_uses_one_round",
                "single_round_live_preview plans exactly one round.",
                "max_rounds",
            )
        )
    if (
        request.mode == AiSandboxRunnerMode.MULTI_ROUND_SHADOW_PREVIEW
        and not request.shadow_preview_acknowledged
    ):
        errors.append(
            _error(
                "shadow_ack_required",
                "multi_round_shadow_preview requires explicit shadow_preview_acknowledged=True.",
                "shadow_preview_acknowledged",
            )
        )
    if (
        request.mode == AiSandboxRunnerMode.REVIEW_GATED_SANDBOX
        and not request.review_gate_required
    ):
        errors.append(
            _error(
                "review_gate_required",
                "review_gated_sandbox requires review_gate_required=True.",
                "review_gate_required",
            )
        )


def _validate_actor_policy(
    request: AiSandboxRunRequest,
    errors: list[AiSandboxRunnerPolicyViolation],
) -> None:
    if request.mode == AiSandboxRunnerMode.READ_MODEL_ONLY:
        return
    keepers = [actor for actor in request.actors if actor.role == AiSandboxActorRole.KEEPER]
    players = [actor for actor in request.actors if actor.role == AiSandboxActorRole.PLAYER]
    if len(keepers) != 1:
        errors.append(
            _error("missing_keeper", "Exactly one keeper actor is required.", "actors")
        )
    if len(players) < 1:
        errors.append(
            _error("actor_missing", "At least one player actor is required.", "actors")
        )
    if len(players) > MAX_SANDBOX_RUNNER_PLAYERS:
        errors.append(
            _error(
                "too_many_players",
                f"Player count must be <= {MAX_SANDBOX_RUNNER_PLAYERS}.",
                "actors",
            )
        )
    seen_actor_ids: set[str] = set()
    seen_orders: set[int] = set()
    for actor in request.actors:
        if not actor.actor_id:
            errors.append(_error("actor_missing", "actor_id is required.", "actor_id"))
        if actor.actor_id in seen_actor_ids:
            errors.append(
                _error("duplicate_actor_id", "Actor ids must be unique.", "actors")
            )
        seen_actor_ids.add(actor.actor_id)
        if actor.order in seen_orders:
            errors.append(
                _error("duplicate_actor_order", "Actor orders must be unique.", "actors")
            )
        seen_orders.add(actor.order)
        if _contains_forbidden_marker(actor.model_profile or ""):
            errors.append(
                _error(
                    "secret_marker_rejected",
                    "model_profile contains a forbidden marker.",
                    "model_profile",
                )
            )
    keeper_ids = {keeper.actor_id for keeper in keepers}
    if any(player.actor_id in keeper_ids for player in players):
        errors.append(
            _error(
                "duplicate_actor_id",
                "Player actor ids must not equal keeper actor id.",
                "actors",
            )
        )


def _validate_base_url(
    request: AiSandboxRunRequest,
    errors: list[AiSandboxRunnerPolicyViolation],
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
                "base_url must point to localhost for sandbox runner plans.",
                "base_url",
            )
        )


def _validate_output_artifact_dir(
    request: AiSandboxRunRequest,
    errors: list[AiSandboxRunnerPolicyViolation],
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


def _validate_forbidden_markers(
    request: AiSandboxRunRequest,
    errors: list[AiSandboxRunnerPolicyViolation],
) -> None:
    fields: list[tuple[str, str]] = [
        ("scenario_title", request.scenario_title),
        ("scene_label", request.scene_label),
        ("model_profile", request.model_profile or ""),
        ("created_by", request.created_by or ""),
    ]
    fields.extend((f"metadata.{key}", value) for key, value in (request.metadata or {}).items())
    for actor in request.actors:
        fields.append(("actor.display_name", actor.display_name))
        fields.append(("actor.model_profile", actor.model_profile or ""))
        fields.extend(
            (f"actor.metadata.{key}", value)
            for key, value in (actor.metadata or {}).items()
        )
    for field, value in fields:
        lowered = value.lower()
        if _contains_direct_execution_marker(lowered):
            errors.append(
                _error(
                    "direct_execution_marker_rejected",
                    "Sandbox runner metadata cannot contain direct execution markers.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    "secret_marker_rejected",
                    "Sandbox runner metadata cannot contain raw or secret markers.",
                    field,
                )
            )
        if "auto_approve" in lowered or "auto approve" in lowered:
            errors.append(
                _error(
                    "direct_execution_marker_rejected",
                    "Sandbox runner metadata cannot request auto approval.",
                    field,
                )
            )


def _round_plans_for(
    request: AiSandboxRunRequest,
    actors_in_order: tuple[AiSandboxActorPlan, ...],
) -> tuple[AiSandboxRoundPlan, ...]:
    if request.mode == AiSandboxRunnerMode.READ_MODEL_ONLY:
        return ()
    if request.mode == AiSandboxRunnerMode.SINGLE_ROUND_LIVE_PREVIEW:
        return (
            _round_plan(
                request=request,
                actors_in_order=actors_in_order,
                round_index=1,
                stop_reason=AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED,
                shadow_preview=False,
            ),
        )
    if request.mode == AiSandboxRunnerMode.MULTI_ROUND_SHADOW_PREVIEW:
        return tuple(
            _round_plan(
                request=request,
                actors_in_order=actors_in_order,
                round_index=index,
                stop_reason=AiSandboxRunnerStopReason.MAX_ROUNDS_REACHED,
                shadow_preview=True,
            )
            for index in range(1, request.max_rounds + 1)
        )
    if request.mode == AiSandboxRunnerMode.REVIEW_GATED_SANDBOX:
        return tuple(
            _round_plan(
                request=request,
                actors_in_order=actors_in_order,
                round_index=index,
                stop_reason=AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED,
                shadow_preview=False,
            )
            for index in range(1, request.max_rounds + 1)
        )
    return ()


def _round_plan(
    *,
    request: AiSandboxRunRequest,
    actors_in_order: tuple[AiSandboxActorPlan, ...],
    round_index: int,
    stop_reason: AiSandboxRunnerStopReason,
    shadow_preview: bool,
) -> AiSandboxRoundPlan:
    return AiSandboxRoundPlan(
        round_index=round_index,
        state_version=request.state_version,
        actors_in_turn_order=actors_in_order,
        expected_stop_reason=stop_reason,
        max_turns=len(actors_in_order),
        visible_summary_required=True,
        dry_run_only=True,
        shadow_preview=shadow_preview,
    )


def _stop_policy_for_mode(
    mode: AiSandboxRunnerMode,
) -> tuple[AiSandboxRunnerStopReason, ...]:
    base = (
        AiSandboxRunnerStopReason.SAFETY_STOP,
        AiSandboxRunnerStopReason.PROVIDER_ERROR,
        AiSandboxRunnerStopReason.VALIDATION_REJECTED,
        AiSandboxRunnerStopReason.VISIBLE_SUMMARY_STALE,
        AiSandboxRunnerStopReason.STATE_VERSION_MISMATCH,
        AiSandboxRunnerStopReason.ACTOR_MISSING,
        AiSandboxRunnerStopReason.SECRET_BOUNDARY_VIOLATION,
        AiSandboxRunnerStopReason.COMBAT_OR_SAN_REQUIRED,
        AiSandboxRunnerStopReason.HUMAN_PAUSE,
    )
    if mode == AiSandboxRunnerMode.MULTI_ROUND_SHADOW_PREVIEW:
        return (*base, AiSandboxRunnerStopReason.MAX_ROUNDS_REACHED, AiSandboxRunnerStopReason.REPEATED_ACTION_LOOP)
    if mode == AiSandboxRunnerMode.REVIEW_GATED_SANDBOX:
        return (*base, AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED)
    if mode == AiSandboxRunnerMode.SINGLE_ROUND_LIVE_PREVIEW:
        return (*base, AiSandboxRunnerStopReason.MANUAL_REVIEW_REQUIRED)
    return base


def _coerce_mode(value: AiSandboxRunnerMode | str) -> AiSandboxRunnerMode:
    if isinstance(value, AiSandboxRunnerMode):
        return value
    return AiSandboxRunnerMode(str(value))


def _coerce_actor_role(value: AiSandboxActorRole | str) -> AiSandboxActorRole:
    if isinstance(value, AiSandboxActorRole):
        return value
    return AiSandboxActorRole(str(value))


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
        key = _normalize_optional_text(raw_key, MAX_SANDBOX_RUNNER_LABEL_LENGTH)
        if not key:
            continue
        normalized[key] = _normalize_required_text(
            raw_value,
            MAX_SANDBOX_RUNNER_METADATA_VALUE_LENGTH,
        )
        if len(normalized) >= MAX_SANDBOX_RUNNER_METADATA_ITEMS:
            break
    return normalized


def _contains_forbidden_marker(value: str) -> bool:
    lowered = value.lower()
    return _contains_direct_execution_marker(lowered) or _contains_secret_marker(lowered)


def _contains_direct_execution_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "execute_directly",
            "authoritative_apply",
            "mutate_state",
            "approve",
            "auto_approve",
            "auto approve",
        )
    )


def _contains_secret_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw_model_output",
            "raw_provider_envelope",
            "api_key",
            "bearer ",
            "sk-",
            "keeper_operator_turn_snapshot",
            "source_index",
            "typed_relation_group",
            "coverage",
            "secret_state_refs",
            "private_notes",
            "ai_player_secret_marker",
        )
    )


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxRunnerPolicyViolation:
    return AiSandboxRunnerPolicyViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxRunnerViolationSeverity.ERROR,
    )


def _warning(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxRunnerPolicyViolation:
    return AiSandboxRunnerPolicyViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxRunnerViolationSeverity.WARNING,
    )
