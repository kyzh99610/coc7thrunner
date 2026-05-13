from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_preview_contract import (
    AiSandboxShadowMemoryEntry,
)


JsonObject = dict[str, Any]

MAX_SHADOW_LOOP_LABEL_LENGTH = 160
MAX_SHADOW_LOOP_METADATA_ITEMS = 12
MAX_SHADOW_LOOP_METADATA_VALUE_LENGTH = 240
MAX_SHADOW_LOOP_PLAYERS = 4
MAX_SHADOW_LOOP_ROUNDS = 3
DEFAULT_SHADOW_LOOP_TIMEOUT_SECONDS = 15
DEFAULT_SHADOW_LOOP_OUTPUT_DIR = "build-artifacts/ai-sandbox-shadow-loop"


class AiSandboxShadowLoopStopReason(StrEnum):
    NONE = "none"
    MAX_ROUNDS_REACHED = "max_rounds_reached"
    MANUAL_REVIEW_REQUIRED = "manual_review_required"
    SAFETY_STOP = "safety_stop"
    PROVIDER_ERROR = "provider_error"
    VALIDATION_REJECTED = "validation_rejected"
    VISIBLE_SUMMARY_STALE = "visible_summary_stale"
    STATE_VERSION_MISMATCH = "state_version_mismatch"
    ACTOR_MISSING = "actor_missing"
    REPEATED_ACTION_LOOP = "repeated_action_loop"
    SECRET_BOUNDARY_VIOLATION = "secret_boundary_violation"
    COMBAT_OR_SAN_REQUIRED = "combat_or_san_required"
    SHADOW_MEMORY_BUDGET_EXHAUSTED = "shadow_memory_budget_exhausted"
    DRIFT_WARNING_NOT_ACKNOWLEDGED = "drift_warning_not_acknowledged"
    DB_MUTATION_DETECTED = "db_mutation_detected"
    TIMEOUT = "timeout"
    HUMAN_PAUSE = "human_pause"


class AiSandboxShadowLoopWarning(StrEnum):
    SHADOW_PREVIEW_NOT_AUTHORITATIVE = "shadow_preview_not_authoritative"
    SYNTHETIC_MEMORY_MAY_DRIFT = "synthetic_memory_may_drift"
    REVIEW_REQUIRED_FOR_PROGRESSION = "review_required_for_progression"
    NO_CANONICAL_MUTATION = "no_canonical_mutation"


class AiSandboxShadowLoopViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class AiSandboxShadowLoopStepStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    SKIPPED_AFTER_STOP = "skipped_after_stop"
    SAFETY_STOP = "safety_stop"
    PROVIDER_ERROR = "provider_error"
    VALIDATION_REJECTED = "validation_rejected"
    VISIBLE_SUMMARY_STALE = "visible_summary_stale"
    TIMEOUT = "timeout"


class AiSandboxShadowLoopRunStatus(StrEnum):
    COMPLETED = "completed"
    STOPPED = "stopped"
    FAILED_SAFE = "failed_safe"


@dataclass(frozen=True)
class AiSandboxShadowLoopViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxShadowLoopViolationSeverity = (
        AiSandboxShadowLoopViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxShadowLoopValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxShadowLoopViolation, ...]
    warnings: tuple[AiSandboxShadowLoopViolation, ...]
    policy_decision: str

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxShadowLoopRequest:
    session_id: str
    scenario_title: str
    scene_label: str
    base_state_version: int
    keeper_actor_id: str
    player_actor_ids: tuple[str, ...]
    max_rounds: int
    base_url: str
    timeout_seconds: int = DEFAULT_SHADOW_LOOP_TIMEOUT_SECONDS
    output_dir: str = DEFAULT_SHADOW_LOOP_OUTPUT_DIR
    shadow_preview_ack: bool = False
    drift_warning_ack: bool = False
    dry_run_only: bool = True
    no_auto_approve: bool = True
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        session_id: str,
        scenario_title: str,
        scene_label: str = "",
        base_state_version: int,
        keeper_actor_id: str,
        player_actor_ids: Sequence[str],
        max_rounds: int,
        base_url: str,
        timeout_seconds: int = DEFAULT_SHADOW_LOOP_TIMEOUT_SECONDS,
        output_dir: str = DEFAULT_SHADOW_LOOP_OUTPUT_DIR,
        shadow_preview_ack: bool = False,
        drift_warning_ack: bool = False,
        dry_run_only: bool = True,
        no_auto_approve: bool = True,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxShadowLoopRequest":
        return cls(
            session_id=_normalize_required_text(session_id, MAX_SHADOW_LOOP_LABEL_LENGTH),
            scenario_title=_normalize_required_text(
                scenario_title,
                MAX_SHADOW_LOOP_LABEL_LENGTH,
            ),
            scene_label=_normalize_optional_text(scene_label, MAX_SHADOW_LOOP_LABEL_LENGTH)
            or "",
            base_state_version=int(base_state_version),
            keeper_actor_id=_normalize_required_text(
                keeper_actor_id,
                MAX_SHADOW_LOOP_LABEL_LENGTH,
            ),
            player_actor_ids=tuple(
                _normalize_required_text(actor_id, MAX_SHADOW_LOOP_LABEL_LENGTH)
                for actor_id in player_actor_ids
            ),
            max_rounds=int(max_rounds),
            base_url=_normalize_required_text(
                base_url,
                MAX_SHADOW_LOOP_METADATA_VALUE_LENGTH,
            ),
            timeout_seconds=int(timeout_seconds),
            output_dir=_normalize_required_text(
                output_dir,
                MAX_SHADOW_LOOP_METADATA_VALUE_LENGTH,
            ),
            shadow_preview_ack=bool(shadow_preview_ack),
            drift_warning_ack=bool(drift_warning_ack),
            dry_run_only=bool(dry_run_only),
            no_auto_approve=bool(no_auto_approve),
            metadata=_normalize_metadata(metadata or {}),
        )

    @property
    def actor_order(self) -> tuple[str, ...]:
        return (self.keeper_actor_id, *self.player_actor_ids)

    def to_payload(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "scenario_title": self.scenario_title,
            "scene_label": self.scene_label,
            "base_state_version": self.base_state_version,
            "keeper_actor_id": self.keeper_actor_id,
            "player_actor_ids": list(self.player_actor_ids),
            "max_rounds": self.max_rounds,
            "base_url": self.base_url,
            "timeout_seconds": self.timeout_seconds,
            "output_dir": self.output_dir,
            "shadow_preview_ack": self.shadow_preview_ack,
            "drift_warning_ack": self.drift_warning_ack,
            "dry_run_only": self.dry_run_only,
            "no_auto_approve": self.no_auto_approve,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxShadowLoopArtifactManifest:
    output_dir: str
    read_model_json: str
    preview_markdown: str
    report_html: str
    smoke_json: str
    smoke_png: str
    run_summary_markdown: str
    write_status: str = "planned"

    @classmethod
    def planned_for(cls, output_dir: str) -> "AiSandboxShadowLoopArtifactManifest":
        normalized_dir = _normalize_output_dir(output_dir)
        return cls(
            output_dir=normalized_dir,
            read_model_json=f"{normalized_dir}/shadow-loop-read-model.json",
            preview_markdown=f"{normalized_dir}/shadow-loop-preview.md",
            report_html=f"{normalized_dir}/shadow-loop-report.html",
            smoke_json=f"{normalized_dir}/shadow-loop-smoke.json",
            smoke_png=f"{normalized_dir}/shadow-loop-smoke.png",
            run_summary_markdown=f"{normalized_dir}/shadow-loop-run-summary.md",
        )

    def to_payload(self) -> JsonObject:
        return {
            "output_dir": self.output_dir,
            "read_model_json": self.read_model_json,
            "preview_markdown": self.preview_markdown,
            "report_html": self.report_html,
            "smoke_json": self.smoke_json,
            "smoke_png": self.smoke_png,
            "run_summary_markdown": self.run_summary_markdown,
            "write_status": self.write_status,
        }


@dataclass(frozen=True)
class AiSandboxShadowLoopPlan:
    request: AiSandboxShadowLoopRequest
    actor_order: tuple[str, ...]
    expected_round_indexes: tuple[int, ...]
    stop_policy: tuple[AiSandboxShadowLoopStopReason, ...]
    artifact_manifest: AiSandboxShadowLoopArtifactManifest
    validation: AiSandboxShadowLoopValidationResult
    can_start: bool
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    requires_human_review: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "not_authoritative", True)
        object.__setattr__(self, "canonical_state_mutated", False)
        object.__setattr__(self, "requires_human_review", True)

    def to_payload(self) -> JsonObject:
        return {
            "request": self.request.to_payload(),
            "actor_order": list(self.actor_order),
            "expected_round_indexes": list(self.expected_round_indexes),
            "stop_policy": [reason.value for reason in self.stop_policy],
            "artifact_manifest": self.artifact_manifest.to_payload(),
            "validation": self.validation.to_payload(),
            "can_start": self.can_start,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "requires_human_review": self.requires_human_review,
        }


@dataclass(frozen=True)
class AiSandboxShadowLoopDbProbeSnapshot:
    state_version: int
    draft_count: int
    reviewed_count: int
    authoritative_count: int
    fingerprint: str

    def unchanged_from(self, previous: "AiSandboxShadowLoopDbProbeSnapshot") -> bool:
        return self == previous

    def to_payload(self) -> JsonObject:
        return {
            "state_version": self.state_version,
            "draft_count": self.draft_count,
            "reviewed_count": self.reviewed_count,
            "authoritative_count": self.authoritative_count,
            "fingerprint": self.fingerprint,
        }


@dataclass(frozen=True)
class AiSandboxShadowContextReference:
    session_id: str
    actor_id: str
    base_state_version: int
    context_fingerprint: str
    metadata: Mapping[str, str] | None = None


@dataclass(frozen=True)
class AiSandboxShadowVisibleSummaryReference:
    actor_id: str
    round_index: int
    state_version: int
    context_fingerprint: str
    summary_fingerprint: str
    metadata: Mapping[str, str] | None = None


@dataclass(frozen=True)
class AiSandboxShadowDryRunPortResult:
    sanitized_result: Mapping[str, Any]
    provider_error: str | None = None
    elapsed_ms: int | None = None


@dataclass(frozen=True)
class AiSandboxShadowCollectedProposal:
    actor_id: str
    round_index: int
    summary: str
    action_label: str
    rationale: str
    proposal_fingerprint: str
    validation_status: str
    safety_warnings: tuple[str, ...] = ()
    metadata: Mapping[str, str] | None = None


@dataclass(frozen=True)
class AiSandboxShadowMemoryDigest:
    entry_count: int
    character_count: int
    digest_fingerprint: str
    budget_remaining: int
    metadata: Mapping[str, str] | None = None


@dataclass(frozen=True)
class AiSandboxShadowSafetyScanResult:
    is_safe: bool
    violations: tuple[AiSandboxShadowLoopViolation, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class AiSandboxShadowLoopStep:
    round_index: int
    status: AiSandboxShadowLoopStepStatus
    stop_reason: AiSandboxShadowLoopStopReason | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class AiSandboxShadowLoopActorStep:
    actor_id: str
    role: AiSandboxActorRole
    round_index: int
    status: AiSandboxShadowLoopStepStatus
    stop_reason: AiSandboxShadowLoopStopReason | None = None
    summary_fingerprint: str | None = None
    proposal_fingerprint: str | None = None
    memory_entry_id: str | None = None
    warnings: tuple[str, ...] = ()
    elapsed_ms: int | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def completed(
        cls,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        summary_fingerprint: str,
        proposal_fingerprint: str,
        memory_entry_id: str,
        elapsed_ms: int | None = None,
    ) -> "AiSandboxShadowLoopActorStep":
        return cls(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            status=AiSandboxShadowLoopStepStatus.COMPLETED,
            summary_fingerprint=summary_fingerprint,
            proposal_fingerprint=proposal_fingerprint,
            memory_entry_id=memory_entry_id,
            elapsed_ms=elapsed_ms,
        )

    @classmethod
    def skipped_after_stop(
        cls,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        stop_reason: AiSandboxShadowLoopStopReason,
    ) -> "AiSandboxShadowLoopActorStep":
        return cls(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            status=AiSandboxShadowLoopStepStatus.SKIPPED_AFTER_STOP,
            stop_reason=stop_reason,
        )


@dataclass(frozen=True)
class AiSandboxShadowLoopRoundResult:
    round_index: int
    actor_steps: tuple[AiSandboxShadowLoopActorStep, ...]
    status: AiSandboxShadowLoopRunStatus
    stop_reason: AiSandboxShadowLoopStopReason | None = None
    memory_digest: AiSandboxShadowMemoryDigest | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class AiSandboxShadowLoopRunResult:
    status: AiSandboxShadowLoopRunStatus
    stop_reason: AiSandboxShadowLoopStopReason
    rounds_completed: int
    actor_steps: tuple[AiSandboxShadowLoopActorStep, ...]
    artifact_manifest: AiSandboxShadowLoopArtifactManifest
    db_pre_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None = None
    db_post_snapshot: AiSandboxShadowLoopDbProbeSnapshot | None = None
    db_unchanged: bool | None = None
    canonical_state_mutated: bool = False
    not_authoritative: bool = True
    requires_human_review: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "canonical_state_mutated", False)
        object.__setattr__(self, "not_authoritative", True)
        object.__setattr__(self, "requires_human_review", True)


@runtime_checkable
class AiSandboxShadowContextLoaderPort(Protocol):
    def load_context(
        self,
        *,
        session_id: str,
        actor_id: str,
        base_state_version: int,
    ) -> AiSandboxShadowContextReference:
        ...


@runtime_checkable
class AiSandboxShadowVisibleSummaryPort(Protocol):
    def build_visible_summary(
        self,
        *,
        actor_id: str,
        round_index: int,
        context: AiSandboxShadowContextReference,
        synthetic_memory_digest: AiSandboxShadowMemoryDigest,
    ) -> AiSandboxShadowVisibleSummaryReference:
        ...


@runtime_checkable
class AiSandboxShadowDryRunClientPort(Protocol):
    def run_dry_run(
        self,
        *,
        actor_id: str,
        visible_summary: AiSandboxShadowVisibleSummaryReference,
        base_url: str,
        timeout_seconds: int,
    ) -> AiSandboxShadowDryRunPortResult:
        ...


@runtime_checkable
class AiSandboxShadowDryRunCollectorPort(Protocol):
    def collect(
        self,
        *,
        actor_id: str,
        round_index: int,
        dry_run_result: Mapping[str, Any],
    ) -> AiSandboxShadowCollectedProposal:
        ...


@runtime_checkable
class AiSandboxShadowMemoryStorePort(Protocol):
    def append(self, entry: AiSandboxShadowMemoryEntry) -> AiSandboxShadowMemoryDigest:
        ...

    def digest_for_actor(self, *, actor_id: str, round_index: int) -> AiSandboxShadowMemoryDigest:
        ...


@runtime_checkable
class AiSandboxShadowReadModelPort(Protocol):
    def build_read_model(
        self,
        *,
        plan: AiSandboxShadowLoopPlan,
        memory_entries: Sequence[AiSandboxShadowMemoryEntry],
    ) -> object:
        ...


@runtime_checkable
class AiSandboxShadowArtifactWriterPort(Protocol):
    def write_artifacts(
        self,
        *,
        plan: AiSandboxShadowLoopPlan,
        run_result: AiSandboxShadowLoopRunResult,
        read_model: object,
    ) -> AiSandboxShadowLoopArtifactManifest:
        ...


@runtime_checkable
class AiSandboxShadowSafetyScannerPort(Protocol):
    def scan_text(self, *, text: str, field: str) -> AiSandboxShadowSafetyScanResult:
        ...


@runtime_checkable
class AiSandboxShadowDbStateProbePort(Protocol):
    def snapshot(self, *, session_id: str) -> AiSandboxShadowLoopDbProbeSnapshot:
        ...


@dataclass(frozen=True)
class AiSandboxShadowLoopPortSet:
    context_loader: AiSandboxShadowContextLoaderPort | None = None
    visible_summary_builder: AiSandboxShadowVisibleSummaryPort | None = None
    dry_run_client: AiSandboxShadowDryRunClientPort | None = None
    dry_run_collector: AiSandboxShadowDryRunCollectorPort | None = None
    synthetic_memory_store: AiSandboxShadowMemoryStorePort | None = None
    read_model_builder: AiSandboxShadowReadModelPort | None = None
    artifact_writer: AiSandboxShadowArtifactWriterPort | None = None
    safety_scanner: AiSandboxShadowSafetyScannerPort | None = None
    db_state_probe: AiSandboxShadowDbStateProbePort | None = None

    def missing_ports(self) -> tuple[str, ...]:
        missing: list[str] = []
        for field_name in (
            "context_loader",
            "visible_summary_builder",
            "dry_run_client",
            "dry_run_collector",
            "synthetic_memory_store",
            "read_model_builder",
            "artifact_writer",
            "safety_scanner",
            "db_state_probe",
        ):
            if getattr(self, field_name) is None:
                missing.append(field_name)
        return tuple(missing)


class AiSandboxShadowLoopStopPolicy:
    def stop_reasons(self) -> tuple[AiSandboxShadowLoopStopReason, ...]:
        return _stop_policy()

    def warnings(self) -> tuple[AiSandboxShadowLoopWarning, ...]:
        return _warnings()


class AiSandboxShadowLoopPolicy:
    def validate_request(
        self,
        request: AiSandboxShadowLoopRequest,
    ) -> AiSandboxShadowLoopValidationResult:
        errors: list[AiSandboxShadowLoopViolation] = []
        _validate_required_fields(request, errors)
        _validate_actor_policy(request, errors)
        _validate_round_policy(request, errors)
        _validate_base_url(request, errors)
        _validate_output_dir(request, errors)
        _validate_boolean_guards(request, errors)
        _validate_marker_fields(request, errors)
        warnings = tuple(
            _warning(warning.value, f"{warning.value} applies to shadow loop prototypes.")
            for warning in _warnings()
        )
        if errors:
            return AiSandboxShadowLoopValidationResult(
                is_valid=False,
                errors=tuple(errors),
                warnings=warnings,
                policy_decision="reject",
            )
        return AiSandboxShadowLoopValidationResult(
            is_valid=True,
            errors=(),
            warnings=warnings,
            policy_decision="allow_contract",
        )

    def build_plan(self, request: AiSandboxShadowLoopRequest) -> AiSandboxShadowLoopPlan:
        validation = self.validate_request(request)
        return AiSandboxShadowLoopPlan(
            request=request,
            actor_order=request.actor_order if validation.is_valid else (),
            expected_round_indexes=(
                tuple(range(1, request.max_rounds + 1)) if validation.is_valid else ()
            ),
            stop_policy=_stop_policy(),
            artifact_manifest=AiSandboxShadowLoopArtifactManifest.planned_for(
                request.output_dir
            ),
            validation=validation,
            can_start=validation.is_valid,
        )


def _validate_required_fields(
    request: AiSandboxShadowLoopRequest,
    errors: list[AiSandboxShadowLoopViolation],
) -> None:
    if not request.session_id:
        errors.append(_error("missing_session_id", "session_id is required.", "session_id"))
    if not request.keeper_actor_id:
        errors.append(_error("missing_keeper", "keeper_actor_id is required.", "keeper_actor_id"))
    if request.base_state_version < 0:
        errors.append(
            _error(
                "invalid_base_state_version",
                "base_state_version must be greater than or equal to zero.",
                "base_state_version",
            )
        )


def _validate_actor_policy(
    request: AiSandboxShadowLoopRequest,
    errors: list[AiSandboxShadowLoopViolation],
) -> None:
    player_count = len(request.player_actor_ids)
    if player_count < 1 or player_count > MAX_SHADOW_LOOP_PLAYERS:
        errors.append(
            _error(
                "invalid_player_count",
                f"player_actor_ids must contain 1-{MAX_SHADOW_LOOP_PLAYERS} players.",
                "player_actor_ids",
            )
        )
    actor_ids = [request.keeper_actor_id, *request.player_actor_ids]
    if len(actor_ids) != len(set(actor_ids)):
        errors.append(_error("duplicate_actor_id", "Actor ids must be unique.", "actors"))


def _validate_round_policy(
    request: AiSandboxShadowLoopRequest,
    errors: list[AiSandboxShadowLoopViolation],
) -> None:
    if request.max_rounds <= 0 or request.max_rounds > MAX_SHADOW_LOOP_ROUNDS:
        errors.append(
            _error(
                "invalid_max_rounds",
                f"max_rounds must be between 1 and {MAX_SHADOW_LOOP_ROUNDS}.",
                "max_rounds",
            )
        )
    if request.timeout_seconds <= 0:
        errors.append(_error("invalid_timeout", "timeout_seconds must be positive.", "timeout"))


def _validate_base_url(
    request: AiSandboxShadowLoopRequest,
    errors: list[AiSandboxShadowLoopViolation],
) -> None:
    if not request.base_url:
        errors.append(
            _error(
                "non_localhost_base_url",
                "base_url is required and must point to localhost.",
                "base_url",
            )
        )
        return
    parsed = urlparse(request.base_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        errors.append(
            _error(
                "non_localhost_base_url",
                "base_url must be HTTP(S) localhost for shadow loop prototypes.",
                "base_url",
            )
        )


def _validate_output_dir(
    request: AiSandboxShadowLoopRequest,
    errors: list[AiSandboxShadowLoopViolation],
) -> None:
    normalized = _normalize_output_dir(request.output_dir)
    if _unsafe_path(normalized) or not normalized.startswith("build-artifacts/"):
        errors.append(
            _error(
                "unsafe_output_dir",
                "output_dir must be relative and under build-artifacts.",
                "output_dir",
            )
        )


def _validate_boolean_guards(
    request: AiSandboxShadowLoopRequest,
    errors: list[AiSandboxShadowLoopViolation],
) -> None:
    if not request.shadow_preview_ack:
        errors.append(
            _error(
                "shadow_preview_not_acknowledged",
                "shadow_preview_ack must be true.",
                "shadow_preview_ack",
            )
        )
    if not request.drift_warning_ack:
        errors.append(
            _error(
                "drift_warning_not_acknowledged",
                "drift_warning_ack must be true.",
                "drift_warning_ack",
            )
        )
    if not request.dry_run_only:
        errors.append(_error("dry_run_only_required", "dry_run_only must be true.", "dry_run_only"))
    if not request.no_auto_approve:
        errors.append(
            _error(
                "no_auto_approve_required",
                "no_auto_approve must be true.",
                "no_auto_approve",
            )
        )


def _validate_marker_fields(
    request: AiSandboxShadowLoopRequest,
    errors: list[AiSandboxShadowLoopViolation],
) -> None:
    fields = {
        "session_id": request.session_id,
        "scenario_title": request.scenario_title,
        "scene_label": request.scene_label,
        "keeper_actor_id": request.keeper_actor_id,
        "output_dir": request.output_dir,
        **{f"player_actor_ids.{index}": actor for index, actor in enumerate(request.player_actor_ids)},
        **{f"metadata.{key}": value for key, value in (request.metadata or {}).items()},
    }
    for field, value in fields.items():
        lowered = value.casefold()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    "raw_marker_rejected",
                    "Shadow loop contract fields cannot contain raw context/model/provider markers.",
                    field,
                )
            )
        if _contains_table_loop_marker(lowered):
            errors.append(
                _error(
                    _loop_marker_rejection_code(),
                    "Shadow loop contract fields cannot request table-loop behavior.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    "authoritative_marker_rejected",
                    "Shadow loop contract fields cannot request autonomous or authoritative behavior.",
                    field,
                )
            )


def _stop_policy() -> tuple[AiSandboxShadowLoopStopReason, ...]:
    return (
        AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED,
        AiSandboxShadowLoopStopReason.MANUAL_REVIEW_REQUIRED,
        AiSandboxShadowLoopStopReason.SAFETY_STOP,
        AiSandboxShadowLoopStopReason.PROVIDER_ERROR,
        AiSandboxShadowLoopStopReason.VALIDATION_REJECTED,
        AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE,
        AiSandboxShadowLoopStopReason.STATE_VERSION_MISMATCH,
        AiSandboxShadowLoopStopReason.ACTOR_MISSING,
        AiSandboxShadowLoopStopReason.REPEATED_ACTION_LOOP,
        AiSandboxShadowLoopStopReason.SECRET_BOUNDARY_VIOLATION,
        AiSandboxShadowLoopStopReason.COMBAT_OR_SAN_REQUIRED,
        AiSandboxShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED,
        AiSandboxShadowLoopStopReason.DRIFT_WARNING_NOT_ACKNOWLEDGED,
        AiSandboxShadowLoopStopReason.DB_MUTATION_DETECTED,
        AiSandboxShadowLoopStopReason.TIMEOUT,
        AiSandboxShadowLoopStopReason.HUMAN_PAUSE,
    )


def _warnings() -> tuple[AiSandboxShadowLoopWarning, ...]:
    return (
        AiSandboxShadowLoopWarning.SHADOW_PREVIEW_NOT_AUTHORITATIVE,
        AiSandboxShadowLoopWarning.SYNTHETIC_MEMORY_MAY_DRIFT,
        AiSandboxShadowLoopWarning.REVIEW_REQUIRED_FOR_PROGRESSION,
        AiSandboxShadowLoopWarning.NO_CANONICAL_MUTATION,
    )


def _normalize_output_dir(value: str) -> str:
    return _normalize_required_text(value, MAX_SHADOW_LOOP_METADATA_VALUE_LENGTH).replace(
        "\\",
        "/",
    ).rstrip("/")


def _unsafe_path(value: str) -> bool:
    return value.startswith("/") or ":" in value or ".." in value.split("/")


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw_model_output",
            "raw_provider_envelope",
            "secret_state_refs",
            "private_notes",
            "ai_player_secret_marker",
        )
    )


def _contains_table_loop_marker(value: str) -> bool:
    loop_word = "table" + "_loop"
    return any(marker in value for marker in ("table-loop", "table loop", loop_word))


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "autonomous",
            "authoritative",
            "canonical_state_mutated=true",
            "execute_directly",
            "mutate_state",
            "auto_approve",
            "auto approve enabled",
        )
    )


def _loop_marker_rejection_code() -> str:
    return "_".join(("table", "loop_marker_rejected"))


def _normalize_required_text(value: Any, limit: int) -> str:
    text = "" if value is None else str(value).strip()
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1].rstrip()}…"


def _normalize_optional_text(value: Any, limit: int) -> str | None:
    text = _normalize_required_text(value, limit)
    return text or None


def _normalize_metadata(value: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for raw_key, raw_value in value.items():
        key = _normalize_optional_text(raw_key, MAX_SHADOW_LOOP_LABEL_LENGTH)
        if not key:
            continue
        normalized[key] = _normalize_required_text(
            raw_value,
            MAX_SHADOW_LOOP_METADATA_VALUE_LENGTH,
        )
        if len(normalized) >= MAX_SHADOW_LOOP_METADATA_ITEMS:
            break
    return normalized


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxShadowLoopViolation:
    return AiSandboxShadowLoopViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxShadowLoopViolationSeverity.ERROR,
    )


def _warning(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxShadowLoopViolation:
    return AiSandboxShadowLoopViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxShadowLoopViolationSeverity.WARNING,
    )
