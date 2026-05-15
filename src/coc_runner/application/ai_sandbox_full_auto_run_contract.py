from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


JsonObject = dict[str, Any]

MAX_FULL_AUTO_LABEL_LENGTH = 160
MAX_FULL_AUTO_METADATA_ITEMS = 16
MAX_FULL_AUTO_METADATA_VALUE_LENGTH = 240
MAX_FULL_AUTO_ROUNDS = 20
MIN_FULL_AUTO_INVESTIGATORS = 2
MAX_FULL_AUTO_INVESTIGATORS = 4


class AiSandboxFullAutoMode(StrEnum):
    FAKE_MODEL = "fake_model"
    MOCKED_HTTP = "mocked_http"
    MANUAL_LOCALHOST = "manual_localhost"
    PROVIDER_BACKED_SANDBOX = "provider_backed_sandbox"


class AiSandboxFullAutoStopReason(StrEnum):
    MAX_ROUNDS_REACHED = "max_rounds_reached"
    SAFETY_STOP = "safety_stop"
    SECRET_BOUNDARY_VIOLATION = "secret_boundary_violation"
    REPEATED_ACTION_LOOP = "repeated_action_loop"
    DRIFT_DETECTED = "drift_detected"
    COMBAT_OR_SAN_REQUIRED = "combat_or_san_required"
    DICE_REQUIRED = "dice_required"
    PROVIDER_ERROR = "provider_error"
    TIMEOUT = "timeout"
    INVALID_JSON = "invalid_json"
    COLLECTOR_MISMATCH = "collector_mismatch"
    VISIBILITY_VIOLATION = "visibility_violation"
    SCENARIO_GENERATION_FAILED = "scenario_generation_failed"
    ACTOR_GENERATION_FAILED = "actor_generation_failed"
    USER_PAUSE = "user_pause"
    MANUAL_REVIEW_REQUIRED = "manual_review_required"
    REVIEW_HANDOFF_REQUIRED = "review_handoff_required"


class AiSandboxGeneratedScenarioSource(StrEnum):
    GENERATED = "generated"
    SCENARIO_PACK = "scenario_pack"
    IMPORTED_ARTIFACT = "imported_artifact"


class AiSandboxFullAutoViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class AiSandboxFullAutoViolationCode(StrEnum):
    MISSING_RUN_ID = "missing_run_id"
    MISSING_SCENARIO_REF = "missing_scenario_ref"
    MISSING_PARTY_REF = "missing_party_ref"
    INVALID_KEEPER_COUNT = "invalid_keeper_count"
    INVALID_PLAYER_COUNT = "invalid_player_count"
    DUPLICATE_ACTOR_ID = "duplicate_actor_id"
    DUPLICATE_ACTOR_ORDER = "duplicate_actor_order"
    INVALID_INVESTIGATOR_COUNT = "invalid_investigator_count"
    PARTY_ACTOR_MISMATCH = "party_actor_mismatch"
    INVALID_MAX_ROUNDS = "invalid_max_rounds"
    SANDBOX_ONLY_ACK_REQUIRED = "sandbox_only_ack_required"
    NON_AUTHORITATIVE_ACK_REQUIRED = "non_authoritative_ack_required"
    DRIFT_WARNING_ACK_REQUIRED = "drift_warning_ack_required"
    CANONICAL_MUTATION_FORBIDDEN_REQUIRED = "canonical_mutation_forbidden_required"
    AUTO_APPROVE_FORBIDDEN_REQUIRED = "auto_approve_forbidden_required"
    TABLE_LOOP_FORBIDDEN_REQUIRED = "table_loop_forbidden_required"
    VISIBILITY_VALIDATION_REQUIRED = "visibility_validation_required"
    SECRET_SCAN_REQUIRED = "secret_scan_required"
    RAW_OUTPUT_SANITIZATION_REQUIRED = "raw_output_sanitization_required"
    HUMAN_REVIEW_FOR_HANDOFF_REQUIRED = "human_review_for_handoff_required"
    INVALID_OUTPUT_DIR = "invalid_output_dir"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    CREDENTIAL_MARKER_REJECTED = "credential_marker_rejected"
    RAW_KP_TRUTH_REJECTED = "raw_kp_truth_rejected"
    RAW_PRIVATE_BACKGROUND_REJECTED = "raw_private_background_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"


@dataclass(frozen=True)
class AiSandboxGeneratedScenarioRef:
    scenario_id: str
    source: AiSandboxGeneratedScenarioSource
    title: str
    public_premise_fingerprint: str
    kp_only_truth_fingerprint: str
    clue_graph_fingerprint: str
    content_notes_fingerprint: str
    language: str = "zh-CN"
    generated_by_profile_id: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        scenario_id: str,
        source: AiSandboxGeneratedScenarioSource | str,
        title: str,
        public_premise_fingerprint: str,
        kp_only_truth_fingerprint: str,
        clue_graph_fingerprint: str,
        content_notes_fingerprint: str,
        language: str = "zh-CN",
        generated_by_profile_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedScenarioRef":
        return cls(
            scenario_id=_normalize_required_text(scenario_id),
            source=_coerce_scenario_source(source),
            title=_normalize_required_text(title),
            public_premise_fingerprint=_normalize_required_text(public_premise_fingerprint),
            kp_only_truth_fingerprint=_normalize_required_text(kp_only_truth_fingerprint),
            clue_graph_fingerprint=_normalize_required_text(clue_graph_fingerprint),
            content_notes_fingerprint=_normalize_required_text(content_notes_fingerprint),
            language=_normalize_required_text(language, 32),
            generated_by_profile_id=_normalize_optional_text(generated_by_profile_id),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "scenario_id": self.scenario_id,
            "source": self.source.value,
            "title": self.title,
            "public_premise_fingerprint": self.public_premise_fingerprint,
            "kp_only_truth_fingerprint": self.kp_only_truth_fingerprint,
            "clue_graph_fingerprint": self.clue_graph_fingerprint,
            "content_notes_fingerprint": self.content_notes_fingerprint,
            "language": self.language,
            "generated_by_profile_id": self.generated_by_profile_id,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedPartyRef:
    party_id: str
    investigator_count: int
    actor_ids: tuple[str, ...]
    public_profiles_fingerprint: str
    private_profiles_fingerprint: str
    model_profile_fingerprints: Mapping[str, str]
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        party_id: str,
        investigator_count: int,
        actor_ids: Sequence[str],
        public_profiles_fingerprint: str,
        private_profiles_fingerprint: str,
        model_profile_fingerprints: Mapping[str, Any],
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedPartyRef":
        return cls(
            party_id=_normalize_required_text(party_id),
            investigator_count=int(investigator_count),
            actor_ids=tuple(_normalize_required_text(actor_id) for actor_id in actor_ids),
            public_profiles_fingerprint=_normalize_required_text(public_profiles_fingerprint),
            private_profiles_fingerprint=_normalize_required_text(private_profiles_fingerprint),
            model_profile_fingerprints=_normalize_metadata(model_profile_fingerprints),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "party_id": self.party_id,
            "investigator_count": self.investigator_count,
            "actor_ids": list(self.actor_ids),
            "public_profiles_fingerprint": self.public_profiles_fingerprint,
            "private_profiles_fingerprint": self.private_profiles_fingerprint,
            "model_profile_fingerprints": dict(self.model_profile_fingerprints),
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxFullAutoActorPlan:
    actor_id: str
    display_name: str
    role: AiSandboxActorRole
    order: int
    model_profile_id: str
    public_profile_fingerprint: str
    private_profile_fingerprint: str | None = None
    visibility_scope: str = "public"
    is_ai_controlled: bool = True
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        actor_id: str,
        display_name: str,
        role: AiSandboxActorRole | str,
        order: int,
        model_profile_id: str,
        public_profile_fingerprint: str,
        private_profile_fingerprint: str | None = None,
        visibility_scope: str = "public",
        is_ai_controlled: bool = True,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxFullAutoActorPlan":
        return cls(
            actor_id=_normalize_required_text(actor_id),
            display_name=_normalize_required_text(display_name),
            role=_coerce_actor_role(role),
            order=int(order),
            model_profile_id=_normalize_required_text(model_profile_id),
            public_profile_fingerprint=_normalize_required_text(public_profile_fingerprint),
            private_profile_fingerprint=_normalize_optional_text(private_profile_fingerprint),
            visibility_scope=_normalize_required_text(visibility_scope),
            is_ai_controlled=bool(is_ai_controlled),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "display_name": self.display_name,
            "role": self.role.value,
            "order": self.order,
            "model_profile_id": self.model_profile_id,
            "public_profile_fingerprint": self.public_profile_fingerprint,
            "private_profile_fingerprint": self.private_profile_fingerprint,
            "visibility_scope": self.visibility_scope,
            "is_ai_controlled": self.is_ai_controlled,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxFullAutoModelProfileRef:
    profile_id: str
    provider_kind: str
    model_name_fingerprint: str
    endpoint_ref: str | None = None
    temperature_profile: str | None = None
    max_output_tokens: int | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        profile_id: str,
        provider_kind: str,
        model_name_fingerprint: str,
        endpoint_ref: str | None = None,
        temperature_profile: str | None = None,
        max_output_tokens: int | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxFullAutoModelProfileRef":
        return cls(
            profile_id=_normalize_required_text(profile_id),
            provider_kind=_normalize_required_text(provider_kind),
            model_name_fingerprint=_normalize_required_text(model_name_fingerprint),
            endpoint_ref=_normalize_optional_text(endpoint_ref),
            temperature_profile=_normalize_optional_text(temperature_profile),
            max_output_tokens=int(max_output_tokens) if max_output_tokens is not None else None,
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "profile_id": self.profile_id,
            "provider_kind": self.provider_kind,
            "endpoint_ref": self.endpoint_ref,
            "model_name_fingerprint": self.model_name_fingerprint,
            "temperature_profile": self.temperature_profile,
            "max_output_tokens": self.max_output_tokens,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxFullAutoLoopPolicy:
    max_rounds: int
    max_investigators: int = MAX_FULL_AUTO_INVESTIGATORS
    allow_ai_kp: bool = True
    allow_ai_players: bool = True
    stop_on_safety: bool = True
    stop_on_combat_or_san: bool = True
    stop_on_dice_required: bool = True
    stop_on_repeated_action_loop: bool = True
    drift_warning_ack: bool = False
    sandbox_only_ack: bool = False
    non_authoritative_ack: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "max_rounds": self.max_rounds,
            "max_investigators": self.max_investigators,
            "allow_ai_kp": self.allow_ai_kp,
            "allow_ai_players": self.allow_ai_players,
            "stop_on_safety": self.stop_on_safety,
            "stop_on_combat_or_san": self.stop_on_combat_or_san,
            "stop_on_dice_required": self.stop_on_dice_required,
            "stop_on_repeated_action_loop": self.stop_on_repeated_action_loop,
            "drift_warning_ack": self.drift_warning_ack,
            "sandbox_only_ack": self.sandbox_only_ack,
            "non_authoritative_ack": self.non_authoritative_ack,
        }


@dataclass(frozen=True)
class AiSandboxFullAutoSafetyPolicy:
    require_visibility_validation: bool = True
    require_secret_scan: bool = True
    require_raw_output_sanitization: bool = True
    require_human_review_for_handoff: bool = True
    forbid_canonical_mutation: bool = True
    forbid_auto_approve: bool = True
    forbid_table_loop: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "require_visibility_validation": self.require_visibility_validation,
            "require_secret_scan": self.require_secret_scan,
            "require_raw_output_sanitization": self.require_raw_output_sanitization,
            "require_human_review_for_handoff": self.require_human_review_for_handoff,
            "forbid_canonical_mutation": self.forbid_canonical_mutation,
            "forbid_auto_approve": self.forbid_auto_approve,
            "forbid_table_loop": self.forbid_table_loop,
        }


@dataclass(frozen=True)
class AiSandboxFullAutoRunRequest:
    run_id: str
    mode: AiSandboxFullAutoMode
    scenario_ref: AiSandboxGeneratedScenarioRef | None
    party_ref: AiSandboxGeneratedPartyRef | None
    actors: tuple[AiSandboxFullAutoActorPlan, ...]
    model_profiles: tuple[AiSandboxFullAutoModelProfileRef, ...]
    loop_policy: AiSandboxFullAutoLoopPolicy
    safety_policy: AiSandboxFullAutoSafetyPolicy
    output_dir: str
    requested_by: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        run_id: str,
        mode: AiSandboxFullAutoMode | str,
        scenario_ref: AiSandboxGeneratedScenarioRef | None,
        party_ref: AiSandboxGeneratedPartyRef | None,
        actors: Sequence[AiSandboxFullAutoActorPlan],
        model_profiles: Sequence[AiSandboxFullAutoModelProfileRef],
        loop_policy: AiSandboxFullAutoLoopPolicy,
        safety_policy: AiSandboxFullAutoSafetyPolicy,
        output_dir: str,
        requested_by: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxFullAutoRunRequest":
        return cls(
            run_id=_normalize_required_text(run_id),
            mode=_coerce_mode(mode),
            scenario_ref=scenario_ref,
            party_ref=party_ref,
            actors=tuple(actors),
            model_profiles=tuple(model_profiles),
            loop_policy=loop_policy,
            safety_policy=safety_policy,
            output_dir=_normalize_required_text(output_dir, MAX_FULL_AUTO_METADATA_VALUE_LENGTH),
            requested_by=_normalize_optional_text(requested_by),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "run_id": self.run_id,
            "mode": self.mode.value,
            "scenario_ref": self.scenario_ref.to_payload() if self.scenario_ref else None,
            "party_ref": self.party_ref.to_payload() if self.party_ref else None,
            "actors": [actor.to_payload() for actor in self.actors],
            "model_profiles": [profile.to_payload() for profile in self.model_profiles],
            "loop_policy": self.loop_policy.to_payload(),
            "safety_policy": self.safety_policy.to_payload(),
            "output_dir": self.output_dir,
            "requested_by": self.requested_by,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxFullAutoValidationViolation:
    code: AiSandboxFullAutoViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxFullAutoViolationSeverity = AiSandboxFullAutoViolationSeverity.ERROR

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxFullAutoValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxFullAutoValidationViolation, ...]
    warnings: tuple[AiSandboxFullAutoValidationViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None
    policy_decision: str = "reject"

    @property
    def errors(self) -> tuple[AiSandboxFullAutoValidationViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxFullAutoRunPlan:
    run_id: str
    mode: AiSandboxFullAutoMode
    scenario_ref: AiSandboxGeneratedScenarioRef | None
    party_ref: AiSandboxGeneratedPartyRef | None
    actors_in_order: tuple[AiSandboxFullAutoActorPlan, ...]
    model_profiles_by_id: Mapping[str, AiSandboxFullAutoModelProfileRef]
    loop_policy: AiSandboxFullAutoLoopPolicy
    safety_policy: AiSandboxFullAutoSafetyPolicy
    initial_stop_reason: AiSandboxFullAutoStopReason | None
    warnings: tuple[AiSandboxFullAutoValidationViolation, ...]
    plan_fingerprint: str
    validation: AiSandboxFullAutoValidationResult
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    requires_human_review_for_handoff: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "not_authoritative", True)
        object.__setattr__(self, "canonical_state_mutated", False)
        object.__setattr__(self, "requires_human_review_for_handoff", True)

    @property
    def can_start(self) -> bool:
        return self.validation.is_valid

    def to_payload(self) -> JsonObject:
        return {
            "run_id": self.run_id,
            "mode": self.mode.value,
            "scenario_ref": self.scenario_ref.to_payload() if self.scenario_ref else None,
            "party_ref": self.party_ref.to_payload() if self.party_ref else None,
            "actors_in_order": [actor.to_payload() for actor in self.actors_in_order],
            "model_profiles_by_id": {
                profile_id: profile.to_payload()
                for profile_id, profile in self.model_profiles_by_id.items()
            },
            "loop_policy": self.loop_policy.to_payload(),
            "safety_policy": self.safety_policy.to_payload(),
            "initial_stop_reason": (
                self.initial_stop_reason.value if self.initial_stop_reason else None
            ),
            "warnings": [warning.to_payload() for warning in self.warnings],
            "plan_fingerprint": self.plan_fingerprint,
            "validation": self.validation.to_payload(),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "requires_human_review_for_handoff": self.requires_human_review_for_handoff,
        }


class AiSandboxFullAutoRunPolicy:
    def validate_request(
        self,
        request: AiSandboxFullAutoRunRequest,
    ) -> AiSandboxFullAutoValidationResult:
        errors: list[AiSandboxFullAutoValidationViolation] = []
        warnings: list[AiSandboxFullAutoValidationViolation] = []

        _validate_required_refs(request, errors)
        _validate_actor_policy(request, errors)
        _validate_loop_policy(request, errors)
        _validate_safety_policy(request, errors)
        _validate_output_dir(request, errors)
        _validate_forbidden_markers(request, errors)

        if errors:
            return AiSandboxFullAutoValidationResult(
                is_valid=False,
                violations=tuple(errors),
                warnings=tuple(warnings),
                sanitized_metadata=_sanitized_metadata(request.metadata or {}),
                policy_decision="reject",
            )
        return AiSandboxFullAutoValidationResult(
            is_valid=True,
            violations=(),
            warnings=tuple(warnings),
            sanitized_metadata=_sanitized_metadata(request.metadata or {}),
            policy_decision="allow_full_auto_sandbox_contract",
        )

    def build_plan(self, request: AiSandboxFullAutoRunRequest) -> AiSandboxFullAutoRunPlan:
        validation = self.validate_request(request)
        actors_in_order = tuple(sorted(request.actors, key=lambda actor: actor.order))
        model_profiles_by_id = {
            profile.profile_id: profile for profile in request.model_profiles
        }
        initial_stop_reason = None if validation.is_valid else AiSandboxFullAutoStopReason.SAFETY_STOP
        fingerprint_payload: JsonObject = {
            "run_id": request.run_id,
            "mode": request.mode.value,
            "scenario_ref": request.scenario_ref.to_payload() if request.scenario_ref else None,
            "party_ref": request.party_ref.to_payload() if request.party_ref else None,
            "actors": [actor.to_payload() for actor in actors_in_order],
            "model_profile_ids": sorted(model_profiles_by_id),
            "loop_policy": request.loop_policy.to_payload(),
            "safety_policy": request.safety_policy.to_payload(),
            "output_dir": request.output_dir,
            "not_authoritative": True,
            "canonical_state_mutated": False,
            "requires_human_review_for_handoff": True,
        }
        return AiSandboxFullAutoRunPlan(
            run_id=request.run_id,
            mode=request.mode,
            scenario_ref=request.scenario_ref,
            party_ref=request.party_ref,
            actors_in_order=actors_in_order,
            model_profiles_by_id=model_profiles_by_id,
            loop_policy=request.loop_policy,
            safety_policy=request.safety_policy,
            initial_stop_reason=initial_stop_reason,
            warnings=validation.warnings,
            plan_fingerprint=stable_fingerprint(fingerprint_payload),
            validation=validation,
        )


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate_required_refs(
    request: AiSandboxFullAutoRunRequest,
    errors: list[AiSandboxFullAutoValidationViolation],
) -> None:
    if not request.run_id:
        errors.append(_error(AiSandboxFullAutoViolationCode.MISSING_RUN_ID, "run_id is required.", "run_id"))
    if request.scenario_ref is None:
        errors.append(
            _error(
                AiSandboxFullAutoViolationCode.MISSING_SCENARIO_REF,
                "scenario_ref is required.",
                "scenario_ref",
            )
        )
    if request.party_ref is None:
        errors.append(
            _error(
                AiSandboxFullAutoViolationCode.MISSING_PARTY_REF,
                "party_ref is required.",
                "party_ref",
            )
        )


def _validate_actor_policy(
    request: AiSandboxFullAutoRunRequest,
    errors: list[AiSandboxFullAutoValidationViolation],
) -> None:
    keepers = [actor for actor in request.actors if actor.role == AiSandboxActorRole.KEEPER]
    players = [actor for actor in request.actors if actor.role == AiSandboxActorRole.PLAYER]
    if len(keepers) != 1:
        errors.append(
            _error(
                AiSandboxFullAutoViolationCode.INVALID_KEEPER_COUNT,
                "Exactly one AI KP actor is required.",
                "actors",
            )
        )
    if len(players) < MIN_FULL_AUTO_INVESTIGATORS or len(players) > MAX_FULL_AUTO_INVESTIGATORS:
        errors.append(
            _error(
                AiSandboxFullAutoViolationCode.INVALID_PLAYER_COUNT,
                "Full-auto sandbox requires 2-4 AI PL actors.",
                "actors",
            )
        )

    seen_actor_ids: set[str] = set()
    seen_orders: set[int] = set()
    for actor in request.actors:
        if actor.actor_id in seen_actor_ids:
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.DUPLICATE_ACTOR_ID,
                    "Actor ids must be unique.",
                    "actors",
                )
            )
        seen_actor_ids.add(actor.actor_id)
        if actor.order in seen_orders:
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.DUPLICATE_ACTOR_ORDER,
                    "Actor orders must be unique.",
                    "actors",
                )
            )
        seen_orders.add(actor.order)

    if request.party_ref is not None:
        if not (
            MIN_FULL_AUTO_INVESTIGATORS
            <= request.party_ref.investigator_count
            <= MAX_FULL_AUTO_INVESTIGATORS
        ):
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.INVALID_INVESTIGATOR_COUNT,
                    "Party investigator_count must be 2-4.",
                    "party_ref.investigator_count",
                )
            )
        if request.loop_policy.max_investigators < MIN_FULL_AUTO_INVESTIGATORS or request.loop_policy.max_investigators > MAX_FULL_AUTO_INVESTIGATORS:
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.INVALID_INVESTIGATOR_COUNT,
                    "loop_policy.max_investigators must be 2-4.",
                    "loop_policy.max_investigators",
                )
            )
        player_ids = {actor.actor_id for actor in players}
        if set(request.party_ref.actor_ids) != player_ids:
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.PARTY_ACTOR_MISMATCH,
                    "Party actor ids must match AI PL actor ids.",
                    "party_ref.actor_ids",
                )
            )


def _validate_loop_policy(
    request: AiSandboxFullAutoRunRequest,
    errors: list[AiSandboxFullAutoValidationViolation],
) -> None:
    policy = request.loop_policy
    if policy.max_rounds <= 0 or policy.max_rounds > MAX_FULL_AUTO_ROUNDS:
        errors.append(
            _error(
                AiSandboxFullAutoViolationCode.INVALID_MAX_ROUNDS,
                f"loop_policy.max_rounds must be 1..{MAX_FULL_AUTO_ROUNDS}.",
                "loop_policy.max_rounds",
            )
        )
    if not policy.sandbox_only_ack:
        errors.append(
            _error(
                AiSandboxFullAutoViolationCode.SANDBOX_ONLY_ACK_REQUIRED,
                "Full-auto run requires sandbox_only_ack.",
                "loop_policy.sandbox_only_ack",
            )
        )
    if not policy.non_authoritative_ack:
        errors.append(
            _error(
                AiSandboxFullAutoViolationCode.NON_AUTHORITATIVE_ACK_REQUIRED,
                "Full-auto run requires non_authoritative_ack.",
                "loop_policy.non_authoritative_ack",
            )
        )
    if policy.max_rounds > 1 and not policy.drift_warning_ack:
        errors.append(
            _error(
                AiSandboxFullAutoViolationCode.DRIFT_WARNING_ACK_REQUIRED,
                "Multi-round sandbox requires drift_warning_ack.",
                "loop_policy.drift_warning_ack",
            )
        )


def _validate_safety_policy(
    request: AiSandboxFullAutoRunRequest,
    errors: list[AiSandboxFullAutoValidationViolation],
) -> None:
    policy = request.safety_policy
    required_flags = (
        (
            policy.forbid_canonical_mutation,
            AiSandboxFullAutoViolationCode.CANONICAL_MUTATION_FORBIDDEN_REQUIRED,
            "safety_policy.forbid_canonical_mutation",
        ),
        (
            policy.forbid_auto_approve,
            AiSandboxFullAutoViolationCode.AUTO_APPROVE_FORBIDDEN_REQUIRED,
            "safety_policy.forbid_auto_approve",
        ),
        (
            policy.forbid_table_loop,
            AiSandboxFullAutoViolationCode.TABLE_LOOP_FORBIDDEN_REQUIRED,
            "safety_policy.forbid_table_loop",
        ),
        (
            policy.require_visibility_validation,
            AiSandboxFullAutoViolationCode.VISIBILITY_VALIDATION_REQUIRED,
            "safety_policy.require_visibility_validation",
        ),
        (
            policy.require_secret_scan,
            AiSandboxFullAutoViolationCode.SECRET_SCAN_REQUIRED,
            "safety_policy.require_secret_scan",
        ),
        (
            policy.require_raw_output_sanitization,
            AiSandboxFullAutoViolationCode.RAW_OUTPUT_SANITIZATION_REQUIRED,
            "safety_policy.require_raw_output_sanitization",
        ),
        (
            policy.require_human_review_for_handoff,
            AiSandboxFullAutoViolationCode.HUMAN_REVIEW_FOR_HANDOFF_REQUIRED,
            "safety_policy.require_human_review_for_handoff",
        ),
    )
    for enabled, code, field in required_flags:
        if not enabled:
            errors.append(_error(code, f"{field} must be true.", field))


def _validate_output_dir(
    request: AiSandboxFullAutoRunRequest,
    errors: list[AiSandboxFullAutoValidationViolation],
) -> None:
    normalized = request.output_dir.replace("\\", "/")
    if (
        not normalized
        or normalized.startswith("/")
        or ":" in normalized
        or ".." in normalized.split("/")
        or not (
            normalized == "tmp"
            or normalized.startswith("tmp/")
            or normalized == "build-artifacts"
            or normalized.startswith("build-artifacts/")
        )
    ):
        errors.append(
            _error(
                AiSandboxFullAutoViolationCode.INVALID_OUTPUT_DIR,
                "output_dir must be a safe relative tmp or build-artifacts path.",
                "output_dir",
            )
        )


def _validate_forbidden_markers(
    request: AiSandboxFullAutoRunRequest,
    errors: list[AiSandboxFullAutoValidationViolation],
) -> None:
    fields: list[tuple[str, str]] = [
        ("run_id", request.run_id),
        ("output_dir", request.output_dir),
        ("requested_by", request.requested_by or ""),
    ]
    fields.extend(_metadata_fields("metadata", request.metadata or {}))
    if request.scenario_ref is not None:
        fields.extend(_metadata_fields("scenario_ref.metadata", request.scenario_ref.metadata or {}))
        _validate_scenario_metadata(request.scenario_ref.metadata or {}, errors)
    if request.party_ref is not None:
        fields.extend(_metadata_fields("party_ref.metadata", request.party_ref.metadata or {}))
        _validate_party_metadata(request.party_ref.metadata or {}, errors)
    for actor in request.actors:
        fields.append(("actor.display_name", actor.display_name))
        fields.extend(_metadata_fields("actor.metadata", actor.metadata or {}))
    for profile in request.model_profiles:
        fields.extend(_metadata_fields("model_profile.metadata", profile.metadata or {}))
        _validate_model_metadata(profile.metadata or {}, errors)

    for field, value in fields:
        lowered = value.lower()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.RAW_MARKER_REJECTED,
                    "Raw provider/model/context markers are forbidden.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.SECRET_MARKER_REJECTED,
                    "Secret/private markers are forbidden.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Canonical/autonomous mutation markers are forbidden.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
                    "Review enqueue, approve, and table-loop markers are forbidden.",
                    field,
                )
            )


def _validate_scenario_metadata(
    metadata: Mapping[str, str],
    errors: list[AiSandboxFullAutoValidationViolation],
) -> None:
    for key, value in metadata.items():
        combined = f"{key} {value}".lower()
        if any(marker in combined for marker in ("kp_only_truth", "kp-only truth", "raw_kp", "hidden_fact", "initial_hidden_facts")):
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.RAW_KP_TRUTH_REJECTED,
                    "Scenario refs must use fingerprints, not raw KP-only truth.",
                    f"scenario_ref.metadata.{key}",
                )
            )


def _validate_party_metadata(
    metadata: Mapping[str, str],
    errors: list[AiSandboxFullAutoValidationViolation],
) -> None:
    for key, value in metadata.items():
        combined = f"{key} {value}".lower()
        if "private_background" in combined or "raw private background" in combined:
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.RAW_PRIVATE_BACKGROUND_REJECTED,
                    "Party refs must use fingerprints, not raw private backgrounds.",
                    f"party_ref.metadata.{key}",
                )
            )


def _validate_model_metadata(
    metadata: Mapping[str, str],
    errors: list[AiSandboxFullAutoValidationViolation],
) -> None:
    for key, value in metadata.items():
        combined = f"{key} {value}".lower()
        if any(marker in combined for marker in ("api_key", "api key", "bearer ", "authorization", "secret_key")):
            errors.append(
                _error(
                    AiSandboxFullAutoViolationCode.CREDENTIAL_MARKER_REJECTED,
                    "Model profile refs must not store API keys, bearer tokens, or raw secrets.",
                    f"model_profile.metadata.{key}",
                )
            )


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> list[tuple[str, str]]:
    return [(f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items()]


def _sanitized_metadata(metadata: Mapping[str, str]) -> Mapping[str, str]:
    return {
        key: value
        for key, value in metadata.items()
        if not _contains_raw_marker(f"{key} {value}".lower())
        and not _contains_secret_marker(f"{key} {value}".lower())
        and not _contains_authoritative_marker(f"{key} {value}".lower())
        and not _contains_review_or_table_loop_marker(f"{key} {value}".lower())
    }


def _normalize_required_text(value: Any, max_length: int = MAX_FULL_AUTO_LABEL_LENGTH) -> str:
    return str(value or "").strip()[:max_length]


def _normalize_optional_text(
    value: Any,
    max_length: int = MAX_FULL_AUTO_LABEL_LENGTH,
) -> str | None:
    normalized = str(value).strip()[:max_length] if value is not None else ""
    return normalized or None


def _normalize_metadata(metadata: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for key, value in list(metadata.items())[:MAX_FULL_AUTO_METADATA_ITEMS]:
        normalized_key = str(key).strip()[:MAX_FULL_AUTO_LABEL_LENGTH]
        if not normalized_key:
            continue
        normalized[normalized_key] = str(value).strip()[:MAX_FULL_AUTO_METADATA_VALUE_LENGTH]
    return normalized


def _coerce_mode(value: AiSandboxFullAutoMode | str) -> AiSandboxFullAutoMode:
    return value if isinstance(value, AiSandboxFullAutoMode) else AiSandboxFullAutoMode(str(value))


def _coerce_actor_role(value: AiSandboxActorRole | str) -> AiSandboxActorRole:
    return value if isinstance(value, AiSandboxActorRole) else AiSandboxActorRole(str(value))


def _coerce_scenario_source(
    value: AiSandboxGeneratedScenarioSource | str,
) -> AiSandboxGeneratedScenarioSource:
    return (
        value
        if isinstance(value, AiSandboxGeneratedScenarioSource)
        else AiSandboxGeneratedScenarioSource(str(value))
    )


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
            "secret_state_refs",
            "private_notes",
            "AI_PLAYER_SECRET_MARKER",
            "hidden clue",
            "hidden clues",
        )
    )


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "autonomous authoritative",
            "autonomous campaign",
            "canonical mutation",
            "canonical_state_mutated=true",
            "mutate_state",
            "authoritative_apply",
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


def _error(
    code: AiSandboxFullAutoViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxFullAutoValidationViolation:
    return AiSandboxFullAutoValidationViolation(
        code=code,
        message=message,
        field=field,
    )
