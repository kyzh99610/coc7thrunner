from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_live_artifact_adapter import (
    AiSandboxLiveArtifactInput,
    AiSandboxLiveArtifactWriteResult,
)
from coc_runner.application.ai_sandbox_live_collector_adapter import (
    AiSandboxLiveCollectorResult,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunClientInput,
    AiSandboxLiveDryRunClientResult,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveCollectedProposal,
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveSyntheticMemoryDigest,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_live_visible_summary_adapter import (
    AiSandboxLiveVisibleSummaryExportResult,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


JsonObject = dict[str, Any]

_ROUND_INDEX = 1
_MAX_ROUNDS = 1

_RAW_OR_SECRET_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
    "hidden_clue",
)
_DIRECT_OR_AUTONOMOUS_MARKERS = (
    "execute_directly",
    "mutate_state",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "autonomous campaign",
    "production ai enabled",
    "auto approve enabled",
)
_TABLE_LOOP_MARKERS = (
    "table_loop",
    "table-loop",
    "table loop",
)
_SAFE_BOUNDARY_PHRASES = (
    "no_auto_approve",
    "no auto approve",
    "no-auto-approve",
    "no_table_loop",
    "no table-loop",
    "no table loop",
    "no-table-loop",
)


class AiSandboxOneRoundLiveShadowLoopStopReason(StrEnum):
    MAX_ROUNDS_REACHED = "max_rounds_reached"
    VALIDATION_FAILED = "validation_failed"
    ACTOR_MISSING = "actor_missing"
    STATE_VERSION_MISMATCH = "state_version_mismatch"
    VISIBLE_SUMMARY_STALE = "visible_summary_stale"
    PROVIDER_ERROR = "provider_error"
    TIMEOUT = "timeout"
    VALIDATION_REJECTED = "validation_rejected"
    SAFETY_STOP = "safety_stop"
    SECRET_BOUNDARY_VIOLATION = "secret_boundary_violation"
    SHADOW_MEMORY_BUDGET_EXHAUSTED = "shadow_memory_budget_exhausted"
    COLLECTOR_MISMATCH = "collector_mismatch"
    DB_MUTATION_DETECTED = "db_mutation_detected"
    ARTIFACT_WRITE_FAILED = "artifact_write_failed"
    HUMAN_PAUSE = "human_pause"


class AiSandboxOneRoundActorStepStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class AiSandboxOneRoundLiveShadowLoopViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxOneRoundLiveShadowLoopViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxOneRoundLiveShadowLoopViolationSeverity = (
        AiSandboxOneRoundLiveShadowLoopViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxOneRoundLiveShadowLoopValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxOneRoundLiveShadowLoopViolation, ...]
    warnings: tuple[AiSandboxOneRoundLiveShadowLoopViolation, ...] = ()
    policy_decision: str = "reject"

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxOneRoundLiveShadowLoopRequest:
    db_url: str
    session_id: str
    keeper_actor_id: str
    player_actor_id: str
    base_state_version: int
    base_url: str
    timeout_seconds: int
    output_dir: str
    shadow_preview_ack: bool
    drift_warning_ack: bool
    allow_localhost_provider: bool
    dry_run_only: bool = True
    no_auto_approve: bool = True
    no_table_loop: bool = True
    no_review_enqueue: bool = True
    max_rounds: int = _MAX_ROUNDS
    scenario_title: str = "AI Sandbox One-Round Live Shadow Loop"
    scene_label: str = "one-round live shadow smoke"
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        db_url: str,
        session_id: str,
        keeper_actor_id: str,
        player_actor_id: str,
        base_state_version: int,
        base_url: str,
        timeout_seconds: int,
        output_dir: str,
        shadow_preview_ack: bool,
        drift_warning_ack: bool,
        allow_localhost_provider: bool,
        dry_run_only: bool = True,
        no_auto_approve: bool = True,
        no_table_loop: bool = True,
        no_review_enqueue: bool = True,
        max_rounds: int = _MAX_ROUNDS,
        scenario_title: str = "AI Sandbox One-Round Live Shadow Loop",
        scene_label: str = "one-round live shadow smoke",
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxOneRoundLiveShadowLoopRequest":
        return cls(
            db_url=_normalize_text(db_url),
            session_id=_normalize_text(session_id),
            keeper_actor_id=_normalize_text(keeper_actor_id),
            player_actor_id=_normalize_text(player_actor_id),
            base_state_version=int(base_state_version),
            base_url=_normalize_text(base_url),
            timeout_seconds=int(timeout_seconds),
            output_dir=_normalize_text(output_dir),
            shadow_preview_ack=bool(shadow_preview_ack),
            drift_warning_ack=bool(drift_warning_ack),
            allow_localhost_provider=bool(allow_localhost_provider),
            dry_run_only=bool(dry_run_only),
            no_auto_approve=bool(no_auto_approve),
            no_table_loop=bool(no_table_loop),
            no_review_enqueue=bool(no_review_enqueue),
            max_rounds=int(max_rounds),
            scenario_title=_normalize_text(scenario_title),
            scene_label=_normalize_text(scene_label),
            metadata=_normalize_metadata(metadata or {}),
        )


@dataclass(frozen=True)
class AiSandboxOneRoundDbProbeSnapshotRef:
    session_id: str
    state_version: int
    draft_count: int
    reviewed_count: int
    authoritative_count: int
    fingerprint: str
    ok: bool = True
    error_code: str | None = None
    metadata: Mapping[str, Any] | None = None

    @classmethod
    def failure(
        cls,
        *,
        session_id: str,
        error_code: str,
    ) -> "AiSandboxOneRoundDbProbeSnapshotRef":
        return cls(
            session_id=session_id,
            state_version=-1,
            draft_count=0,
            reviewed_count=0,
            authoritative_count=0,
            fingerprint="db-probe-failed",
            ok=False,
            error_code=error_code,
            metadata={"status": error_code},
        )

    def unchanged_from(
        self,
        previous: "AiSandboxOneRoundDbProbeSnapshotRef",
    ) -> bool:
        return (
            self.ok
            and previous.ok
            and self.state_version == previous.state_version
            and self.draft_count == previous.draft_count
            and self.reviewed_count == previous.reviewed_count
            and self.authoritative_count == previous.authoritative_count
            and self.fingerprint == previous.fingerprint
        )

    def to_log_metadata(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "state_version": self.state_version,
            "draft_count": self.draft_count,
            "reviewed_count": self.reviewed_count,
            "authoritative_count": self.authoritative_count,
            "fingerprint": self.fingerprint,
            "status": "ok" if self.ok else "failed",
            "error_code": self.error_code,
            "metadata": _safe_metadata(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxOneRoundActorStepTrace:
    actor_id: str
    role: AiSandboxActorRole
    status: AiSandboxOneRoundActorStepStatus
    stop_reason: str | None
    state_version: int | None = None
    context_fingerprint: str | None = None
    summary_fingerprint: str | None = None
    synthetic_memory_fingerprint: str | None = None
    proposal_fingerprint: str | None = None
    elapsed_ms: int | None = None
    warning_codes: tuple[str, ...] = ()

    def to_log_metadata(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "role": self.role.value,
            "status": self.status.value,
            "stop_reason": self.stop_reason,
            "state_version": self.state_version,
            "context_fingerprint": self.context_fingerprint,
            "summary_fingerprint": self.summary_fingerprint,
            "synthetic_memory_fingerprint": self.synthetic_memory_fingerprint,
            "proposal_fingerprint": self.proposal_fingerprint,
            "elapsed_ms": self.elapsed_ms,
            "warning_codes": list(self.warning_codes),
        }


@dataclass(frozen=True)
class AiSandboxOneRoundLiveShadowLoopTrace:
    adapter_call_order: tuple[str, ...]
    validation: AiSandboxOneRoundLiveShadowLoopValidationResult
    db_pre_snapshot_metadata: Mapping[str, Any] | None
    db_post_snapshot_metadata: Mapping[str, Any] | None
    keeper_step: AiSandboxOneRoundActorStepTrace | None
    player_step: AiSandboxOneRoundActorStepTrace | None
    stop_reason: str
    artifact_status: str | None = None
    artifact_paths: Mapping[str, str] | None = None

    def to_log_metadata(self) -> JsonObject:
        return {
            "adapter_call_order": list(self.adapter_call_order),
            "validation": self.validation.to_payload(),
            "db_pre": _safe_metadata(self.db_pre_snapshot_metadata or {}),
            "db_post": _safe_metadata(self.db_post_snapshot_metadata or {}),
            "keeper_step": (
                self.keeper_step.to_log_metadata() if self.keeper_step else None
            ),
            "player_step": (
                self.player_step.to_log_metadata() if self.player_step else None
            ),
            "stop_reason": self.stop_reason,
            "artifact_status": self.artifact_status,
            "artifact_paths": dict(self.artifact_paths or {}),
        }


@dataclass(frozen=True)
class AiSandboxOneRoundLiveShadowLoopResult:
    success: bool
    stop_reason: str
    rounds_completed: int
    db_unchanged: bool | None
    canonical_state_mutated: bool
    not_authoritative: bool
    requires_human_review: bool
    validation: AiSandboxOneRoundLiveShadowLoopValidationResult
    trace: AiSandboxOneRoundLiveShadowLoopTrace
    artifact_result: AiSandboxLiveArtifactWriteResult | None = None

    def to_log_metadata(self) -> JsonObject:
        return {
            "success": self.success,
            "stop_reason": self.stop_reason,
            "rounds_completed": self.rounds_completed,
            "db_unchanged": self.db_unchanged,
            "canonical_state_mutated": self.canonical_state_mutated,
            "not_authoritative": self.not_authoritative,
            "requires_human_review": self.requires_human_review,
            "trace": self.trace.to_log_metadata(),
        }


class AiSandboxOneRoundDbProbeAdapter(Protocol):
    def snapshot(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        phase: str,
    ) -> AiSandboxOneRoundDbProbeSnapshotRef:
        ...


class AiSandboxOneRoundVisibleSummaryAdapter(Protocol):
    def export_visible_summary(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        synthetic_memory_digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> AiSandboxLiveVisibleSummaryExportResult:
        ...


class AiSandboxOneRoundDryRunClientAdapter(Protocol):
    def run_dry_run(
        self,
        request: AiSandboxLiveDryRunClientInput,
    ) -> AiSandboxLiveDryRunClientResult:
        ...


class AiSandboxOneRoundCollectorAdapter(Protocol):
    def collect(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        dry_run_result: AiSandboxLiveDryRunClientResult,
    ) -> AiSandboxLiveCollectorResult:
        ...


class AiSandboxOneRoundSyntheticMemoryAdapter(Protocol):
    @property
    def initial_digest(self) -> AiSandboxLiveSyntheticMemoryDigest:
        ...

    def append_proposal(
        self,
        proposal: AiSandboxLiveCollectedProposal,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        ...


class AiSandboxOneRoundArtifactAdapter(Protocol):
    def write_artifacts(
        self,
        request: AiSandboxLiveArtifactInput,
    ) -> AiSandboxLiveArtifactWriteResult:
        ...


@dataclass(frozen=True)
class AiSandboxOneRoundLiveShadowLoopAdapters:
    db_probe_adapter: AiSandboxOneRoundDbProbeAdapter
    visible_summary_adapter: AiSandboxOneRoundVisibleSummaryAdapter
    dry_run_client_adapter: AiSandboxOneRoundDryRunClientAdapter
    collector_adapter: AiSandboxOneRoundCollectorAdapter
    synthetic_memory_adapter: AiSandboxOneRoundSyntheticMemoryAdapter
    artifact_adapter: AiSandboxOneRoundArtifactAdapter


class AiSandboxOneRoundLiveShadowLoopPolicy:
    def validate_request(
        self,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
    ) -> AiSandboxOneRoundLiveShadowLoopValidationResult:
        errors: list[AiSandboxOneRoundLiveShadowLoopViolation] = []

        if not request.db_url:
            errors.append(_error("missing_db_url", "db_url is required.", "db_url"))
        if not request.session_id:
            errors.append(_error("missing_session_id", "session_id is required.", "session_id"))
        if not request.keeper_actor_id:
            errors.append(
                _error(
                    "missing_keeper_actor_id",
                    "keeper_actor_id is required.",
                    "keeper_actor_id",
                )
            )
        if not request.player_actor_id:
            errors.append(
                _error(
                    "missing_player_actor_id",
                    "player_actor_id is required.",
                    "player_actor_id",
                )
            )
        if request.keeper_actor_id and request.keeper_actor_id == request.player_actor_id:
            errors.append(_error("duplicate_actor_id", "Keeper and Player must differ.", "actors"))
        if request.base_state_version < 0:
            errors.append(
                _error(
                    "invalid_base_state_version",
                    "base_state_version must be non-negative.",
                    "base_state_version",
                )
            )
        if not _is_localhost_url(request.base_url):
            errors.append(
                _error(
                    "non_localhost_base_url",
                    "base_url must be an HTTP(S) localhost URL.",
                    "base_url",
                )
            )
        if request.timeout_seconds < 1 or request.timeout_seconds > 120:
            errors.append(
                _error(
                    "invalid_timeout_seconds",
                    "timeout_seconds must be between 1 and 120.",
                    "timeout_seconds",
                )
            )
        if request.max_rounds != _MAX_ROUNDS:
            errors.append(
                _error(
                    "invalid_max_rounds",
                    "one-round live shadow loop requires max_rounds=1.",
                    "max_rounds",
                )
            )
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
        if not request.allow_localhost_provider:
            errors.append(
                _error(
                    "allow_localhost_provider_required",
                    "allow_localhost_provider must be true.",
                    "allow_localhost_provider",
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
        if not request.no_table_loop:
            errors.append(_error("no_table_loop_required", "no_table_loop must be true.", "no_table_loop"))
        if not request.no_review_enqueue:
            errors.append(
                _error(
                    "no_review_enqueue_required",
                    "no_review_enqueue must be true.",
                    "no_review_enqueue",
                )
            )

        errors.extend(_scan_request_for_markers(request))

        warnings = (
            AiSandboxOneRoundLiveShadowLoopViolation(
                code="one_round_fake_adapter_wiring_only",
                message=(
                    "This service scaffold wires fake adapters only; it does not "
                    "call providers or mutate canonical state."
                ),
                severity=AiSandboxOneRoundLiveShadowLoopViolationSeverity.WARNING,
            ),
        )
        if errors:
            return AiSandboxOneRoundLiveShadowLoopValidationResult(
                is_valid=False,
                errors=tuple(errors),
                warnings=warnings,
                policy_decision="reject",
            )
        return AiSandboxOneRoundLiveShadowLoopValidationResult(
            is_valid=True,
            errors=(),
            warnings=warnings,
            policy_decision="allow_one_round_fake_adapter_wiring",
        )


class AiSandboxOneRoundLiveShadowLoopService:
    def __init__(
        self,
        adapters: AiSandboxOneRoundLiveShadowLoopAdapters,
        *,
        policy: AiSandboxOneRoundLiveShadowLoopPolicy | None = None,
    ) -> None:
        self._adapters = adapters
        self._policy = policy or AiSandboxOneRoundLiveShadowLoopPolicy()

    def run(
        self,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
    ) -> AiSandboxOneRoundLiveShadowLoopResult:
        validation = self._policy.validate_request(request)
        if not validation.is_valid:
            return _result(
                validation=validation,
                call_order=(),
                db_pre=None,
                db_post=None,
                keeper_step=None,
                player_step=None,
                stop_reason=AiSandboxOneRoundLiveShadowLoopStopReason.VALIDATION_FAILED.value,
                artifact_result=None,
                db_unchanged=None,
                rounds_completed=0,
            )

        call_order: list[str] = []
        visible_refs: list[Mapping[str, Any]] = []
        dry_run_refs: list[Mapping[str, Any]] = []
        proposals: list[AiSandboxLiveCollectedProposal] = []
        warnings: list[str] = []

        db_pre = self._snapshot_db(request, phase="pre", call_order=call_order)
        if not db_pre.ok:
            return _result(
                validation=validation,
                call_order=tuple(call_order),
                db_pre=db_pre,
                db_post=None,
                keeper_step=None,
                player_step=None,
                stop_reason=db_pre.error_code
                or AiSandboxOneRoundLiveShadowLoopStopReason.VALIDATION_FAILED.value,
                artifact_result=None,
                db_unchanged=None,
                rounds_completed=0,
            )

        digest = self._adapters.synthetic_memory_adapter.initial_digest
        keeper_step, digest = self._run_actor_step(
            request=request,
            actor_id=request.keeper_actor_id,
            role=AiSandboxActorRole.KEEPER,
            digest=digest,
            call_order=call_order,
            visible_refs=visible_refs,
            dry_run_refs=dry_run_refs,
            proposals=proposals,
        )
        stop_reason = keeper_step.stop_reason
        player_step: AiSandboxOneRoundActorStepTrace | None = None

        if keeper_step.status == AiSandboxOneRoundActorStepStatus.COMPLETED:
            player_step, digest = self._run_actor_step(
                request=request,
                actor_id=request.player_actor_id,
                role=AiSandboxActorRole.PLAYER,
                digest=digest,
                call_order=call_order,
                visible_refs=visible_refs,
                dry_run_refs=dry_run_refs,
                proposals=proposals,
            )
            stop_reason = player_step.stop_reason
        else:
            player_step = AiSandboxOneRoundActorStepTrace(
                actor_id=request.player_actor_id,
                role=AiSandboxActorRole.PLAYER,
                status=AiSandboxOneRoundActorStepStatus.SKIPPED,
                stop_reason="keeper_step_failed",
            )

        db_post = self._snapshot_db(request, phase="post", call_order=call_order)
        db_unchanged = db_post.ok and db_post.unchanged_from(db_pre)
        if not db_unchanged:
            stop_reason = AiSandboxOneRoundLiveShadowLoopStopReason.DB_MUTATION_DETECTED.value

        if stop_reason is None:
            stop_reason = AiSandboxOneRoundLiveShadowLoopStopReason.MAX_ROUNDS_REACHED.value

        artifact_result = self._write_artifact(
            request=request,
            call_order=call_order,
            db_pre=db_pre,
            db_post=db_post,
            db_unchanged=db_unchanged,
            visible_refs=visible_refs,
            dry_run_refs=dry_run_refs,
            proposals=proposals,
            digest=digest,
            stop_reason=stop_reason,
            rounds_completed=1
            if stop_reason == AiSandboxOneRoundLiveShadowLoopStopReason.MAX_ROUNDS_REACHED.value
            else 0,
            warnings=tuple(warnings),
        )
        artifact_status = "success" if artifact_result.success else "failed"
        if not artifact_result.success:
            stop_reason = AiSandboxOneRoundLiveShadowLoopStopReason.ARTIFACT_WRITE_FAILED.value

        return _result(
            validation=validation,
            call_order=tuple(call_order),
            db_pre=db_pre,
            db_post=db_post,
            keeper_step=keeper_step,
            player_step=player_step,
            stop_reason=stop_reason,
            artifact_result=artifact_result,
            db_unchanged=db_unchanged,
            rounds_completed=1
            if stop_reason == AiSandboxOneRoundLiveShadowLoopStopReason.MAX_ROUNDS_REACHED.value
            else 0,
            artifact_status=artifact_status,
        )

    def _snapshot_db(
        self,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        *,
        phase: str,
        call_order: list[str],
    ) -> AiSandboxOneRoundDbProbeSnapshotRef:
        call_order.append(f"db_{phase}")
        return self._adapters.db_probe_adapter.snapshot(
            request=request,
            phase=phase,
        )

    def _run_actor_step(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        digest: AiSandboxLiveSyntheticMemoryDigest,
        call_order: list[str],
        visible_refs: list[Mapping[str, Any]],
        dry_run_refs: list[Mapping[str, Any]],
        proposals: list[AiSandboxLiveCollectedProposal],
    ) -> tuple[AiSandboxOneRoundActorStepTrace, AiSandboxLiveSyntheticMemoryDigest]:
        label = "keeper" if role == AiSandboxActorRole.KEEPER else "player"

        call_order.append(f"{label}_visible")
        visible = self._adapters.visible_summary_adapter.export_visible_summary(
            request=request,
            actor_id=actor_id,
            role=role,
            round_index=_ROUND_INDEX,
            synthetic_memory_digest=digest,
        )
        if not visible.ok or visible.visible_summary_ref is None:
            stop_reason = _stop_reason_from_visible_summary(visible)
            return (
                _step_trace(
                    actor_id=actor_id,
                    role=role,
                    status=AiSandboxOneRoundActorStepStatus.FAILED,
                    stop_reason=stop_reason,
                    synthetic_memory_fingerprint=digest.memory_fingerprint,
                    warning_codes=_validation_codes(visible.validation),
                ),
                digest,
            )

        ref = visible.visible_summary_ref
        visible_refs.append(_visible_ref_metadata(ref))
        stale_reason = _visible_summary_stale_reason(request, ref, digest)
        if stale_reason is not None:
            return (
                _step_trace(
                    actor_id=actor_id,
                    role=role,
                    status=AiSandboxOneRoundActorStepStatus.FAILED,
                    stop_reason=stale_reason,
                    visible_summary_ref=ref,
                    warning_codes=("visible_summary_stale",),
                ),
                digest,
            )

        call_order.append(f"{label}_dry_run")
        dry_run = self._adapters.dry_run_client_adapter.run_dry_run(
            AiSandboxLiveDryRunClientInput.build(
                session_id=request.session_id,
                actor_id=actor_id,
                role=role,
                round_index=_ROUND_INDEX,
                base_url=request.base_url,
                timeout_seconds=request.timeout_seconds,
                allow_localhost_provider=request.allow_localhost_provider,
                dry_run_only=request.dry_run_only,
                no_auto_approve=request.no_auto_approve,
                no_table_loop=request.no_table_loop,
                visible_summary_ref=ref,
                visible_summary_payload=None,
                synthetic_memory_fingerprint=ref.synthetic_memory_fingerprint,
            )
        )
        dry_run_refs.append(_dry_run_metadata(dry_run))
        dry_run_stop = _stop_reason_from_dry_run(dry_run)
        if dry_run_stop is not None:
            return (
                _step_trace(
                    actor_id=actor_id,
                    role=role,
                    status=AiSandboxOneRoundActorStepStatus.FAILED,
                    stop_reason=dry_run_stop,
                    visible_summary_ref=ref,
                    dry_run=dry_run,
                ),
                digest,
            )

        call_order.append(f"{label}_collect")
        collected = self._adapters.collector_adapter.collect(
            request=request,
            actor_id=actor_id,
            role=role,
            round_index=_ROUND_INDEX,
            dry_run_result=dry_run,
        )
        collect_stop = _stop_reason_from_collector(collected)
        if collect_stop is not None or collected.collected_proposal is None:
            return (
                _step_trace(
                    actor_id=actor_id,
                    role=role,
                    status=AiSandboxOneRoundActorStepStatus.FAILED,
                    stop_reason=collect_stop
                    or AiSandboxOneRoundLiveShadowLoopStopReason.COLLECTOR_MISMATCH.value,
                    visible_summary_ref=ref,
                    dry_run=dry_run,
                    collector=collected,
                ),
                digest,
            )

        proposal = collected.collected_proposal
        safety_stop = _proposal_safety_stop(proposal)
        if safety_stop is not None:
            return (
                _step_trace(
                    actor_id=actor_id,
                    role=role,
                    status=AiSandboxOneRoundActorStepStatus.FAILED,
                    stop_reason=safety_stop,
                    visible_summary_ref=ref,
                    dry_run=dry_run,
                    collector=collected,
                    warning_codes=("safety_marker_rejected",),
                ),
                digest,
            )

        proposals.append(proposal)
        call_order.append(f"memory_append_{label}")
        next_digest = self._adapters.synthetic_memory_adapter.append_proposal(proposal)
        memory_stop = _synthetic_memory_stop(next_digest)
        if memory_stop is not None:
            return (
                _step_trace(
                    actor_id=actor_id,
                    role=role,
                    status=AiSandboxOneRoundActorStepStatus.FAILED,
                    stop_reason=memory_stop,
                    visible_summary_ref=ref,
                    dry_run=dry_run,
                    collector=collected,
                    synthetic_memory_fingerprint=next_digest.memory_fingerprint,
                ),
                next_digest,
            )

        return (
            _step_trace(
                actor_id=actor_id,
                role=role,
                status=AiSandboxOneRoundActorStepStatus.COMPLETED,
                stop_reason=None,
                visible_summary_ref=ref,
                dry_run=dry_run,
                collector=collected,
                synthetic_memory_fingerprint=next_digest.memory_fingerprint,
            ),
            next_digest,
        )

    def _write_artifact(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        call_order: list[str],
        db_pre: AiSandboxOneRoundDbProbeSnapshotRef,
        db_post: AiSandboxOneRoundDbProbeSnapshotRef,
        db_unchanged: bool,
        visible_refs: Sequence[Mapping[str, Any]],
        dry_run_refs: Sequence[Mapping[str, Any]],
        proposals: Sequence[AiSandboxLiveCollectedProposal],
        digest: AiSandboxLiveSyntheticMemoryDigest,
        stop_reason: str,
        rounds_completed: int,
        warnings: Sequence[str],
    ) -> AiSandboxLiveArtifactWriteResult:
        call_order.append("artifact_write")
        artifact_input = AiSandboxLiveArtifactInput.build(
            session_id=request.session_id,
            scenario_title=request.scenario_title,
            scene_label=request.scene_label,
            base_state_version=request.base_state_version,
            stop_reason=stop_reason,
            rounds_completed=rounds_completed,
            max_rounds=request.max_rounds,
            db_pre_snapshot_metadata=db_pre.to_log_metadata(),
            db_post_snapshot_metadata=db_post.to_log_metadata(),
            db_unchanged=db_unchanged,
            visible_summary_refs_metadata=tuple(visible_refs),
            dry_run_results_metadata=tuple(dry_run_refs),
            collected_proposals=tuple(proposals),
            synthetic_memory_digest_metadata=_synthetic_memory_metadata(digest),
            output_dir=request.output_dir,
            request_flags={
                "dry_run_only": request.dry_run_only,
                "no_auto_approve": request.no_auto_approve,
                "no_table_loop": request.no_table_loop,
                "no_review_enqueue": request.no_review_enqueue,
                "allow_localhost_provider": request.allow_localhost_provider,
            },
            canonical_state_mutated=False,
            not_authoritative=True,
            requires_human_review=True,
            warnings=tuple(warnings),
        )
        return self._adapters.artifact_adapter.write_artifacts(artifact_input)


def _result(
    *,
    validation: AiSandboxOneRoundLiveShadowLoopValidationResult,
    call_order: Sequence[str],
    db_pre: AiSandboxOneRoundDbProbeSnapshotRef | None,
    db_post: AiSandboxOneRoundDbProbeSnapshotRef | None,
    keeper_step: AiSandboxOneRoundActorStepTrace | None,
    player_step: AiSandboxOneRoundActorStepTrace | None,
    stop_reason: str,
    artifact_result: AiSandboxLiveArtifactWriteResult | None,
    db_unchanged: bool | None,
    rounds_completed: int,
    artifact_status: str | None = None,
) -> AiSandboxOneRoundLiveShadowLoopResult:
    artifact_paths: Mapping[str, str] | None = None
    if artifact_result is not None:
        artifact_paths = artifact_result.bundle.files()
    trace = AiSandboxOneRoundLiveShadowLoopTrace(
        adapter_call_order=tuple(call_order),
        validation=validation,
        db_pre_snapshot_metadata=db_pre.to_log_metadata() if db_pre else None,
        db_post_snapshot_metadata=db_post.to_log_metadata() if db_post else None,
        keeper_step=keeper_step,
        player_step=player_step,
        stop_reason=stop_reason,
        artifact_status=artifact_status,
        artifact_paths=artifact_paths,
    )
    return AiSandboxOneRoundLiveShadowLoopResult(
        success=stop_reason == AiSandboxOneRoundLiveShadowLoopStopReason.MAX_ROUNDS_REACHED.value,
        stop_reason=stop_reason,
        rounds_completed=rounds_completed,
        db_unchanged=db_unchanged,
        canonical_state_mutated=False,
        not_authoritative=True,
        requires_human_review=True,
        validation=validation,
        trace=trace,
        artifact_result=artifact_result,
    )


def _step_trace(
    *,
    actor_id: str,
    role: AiSandboxActorRole,
    status: AiSandboxOneRoundActorStepStatus,
    stop_reason: str | None,
    visible_summary_ref: AiSandboxLiveVisibleSummaryRef | None = None,
    dry_run: AiSandboxLiveDryRunClientResult | None = None,
    collector: AiSandboxLiveCollectorResult | None = None,
    synthetic_memory_fingerprint: str | None = None,
    warning_codes: Sequence[str] = (),
) -> AiSandboxOneRoundActorStepTrace:
    return AiSandboxOneRoundActorStepTrace(
        actor_id=actor_id,
        role=role,
        status=status,
        stop_reason=stop_reason,
        state_version=(
            visible_summary_ref.state_version
            if visible_summary_ref
            else dry_run.state_version
            if dry_run
            else collector.state_version
            if collector
            else None
        ),
        context_fingerprint=(
            visible_summary_ref.context_fingerprint
            if visible_summary_ref
            else dry_run.context_fingerprint
            if dry_run
            else collector.context_fingerprint
            if collector
            else None
        ),
        summary_fingerprint=(
            visible_summary_ref.summary_fingerprint
            if visible_summary_ref
            else dry_run.summary_fingerprint
            if dry_run
            else collector.summary_fingerprint
            if collector
            else None
        ),
        synthetic_memory_fingerprint=synthetic_memory_fingerprint
        or (
            visible_summary_ref.synthetic_memory_fingerprint
            if visible_summary_ref
            else dry_run.synthetic_memory_fingerprint
            if dry_run
            else collector.synthetic_memory_fingerprint
            if collector
            else None
        ),
        proposal_fingerprint=(
            collector.proposal_fingerprint
            if collector and collector.proposal_fingerprint
            else dry_run.proposal_fingerprint
            if dry_run
            else None
        ),
        elapsed_ms=dry_run.elapsed_ms if dry_run else collector.elapsed_ms if collector else None,
        warning_codes=tuple(warning_codes),
    )


def _visible_ref_metadata(ref: AiSandboxLiveVisibleSummaryRef) -> JsonObject:
    return {
        "actor_id": ref.actor_id,
        "role": ref.role.value,
        "round_index": ref.round_index,
        "state_version": ref.state_version,
        "context_fingerprint": ref.context_fingerprint,
        "summary_fingerprint": ref.summary_fingerprint,
        "synthetic_memory_fingerprint": ref.synthetic_memory_fingerprint,
    }


def _dry_run_metadata(result: AiSandboxLiveDryRunClientResult) -> JsonObject:
    return {
        "status": result.status.value,
        "provider_error_code": result.provider_error_code,
        "elapsed_ms": result.elapsed_ms,
        "proposal_fingerprint": result.proposal_fingerprint,
        "state_version": result.state_version,
        "context_fingerprint": result.context_fingerprint,
        "summary_fingerprint": result.summary_fingerprint,
        "synthetic_memory_fingerprint": result.synthetic_memory_fingerprint,
    }


def _synthetic_memory_metadata(
    digest: AiSandboxLiveSyntheticMemoryDigest,
) -> JsonObject:
    return {
        "memory_fingerprint": digest.memory_fingerprint,
        "visible_public_count": digest.visible_public_count,
        "keeper_only_count": digest.keeper_only_count,
        "actor_private_count": digest.actor_private_count,
        "character_count": digest.character_count,
        "budget_remaining": digest.budget_remaining,
        "drift_risk_level": digest.drift_risk_level,
    }


def _stop_reason_from_visible_summary(
    result: AiSandboxLiveVisibleSummaryExportResult,
) -> str:
    codes = _validation_codes(result.validation)
    if "visible_summary_stale" in codes:
        return AiSandboxOneRoundLiveShadowLoopStopReason.VISIBLE_SUMMARY_STALE.value
    if "secret_boundary_violation" in codes:
        return AiSandboxOneRoundLiveShadowLoopStopReason.SECRET_BOUNDARY_VIOLATION.value
    return AiSandboxOneRoundLiveShadowLoopStopReason.VALIDATION_REJECTED.value


def _visible_summary_stale_reason(
    request: AiSandboxOneRoundLiveShadowLoopRequest,
    ref: AiSandboxLiveVisibleSummaryRef,
    digest: AiSandboxLiveSyntheticMemoryDigest,
) -> str | None:
    if ref.state_version != request.base_state_version:
        return AiSandboxOneRoundLiveShadowLoopStopReason.VISIBLE_SUMMARY_STALE.value
    if ref.synthetic_memory_fingerprint != digest.memory_fingerprint:
        return AiSandboxOneRoundLiveShadowLoopStopReason.VISIBLE_SUMMARY_STALE.value
    if not ref.context_fingerprint or not ref.summary_fingerprint:
        return AiSandboxOneRoundLiveShadowLoopStopReason.VISIBLE_SUMMARY_STALE.value
    return None


def _stop_reason_from_dry_run(
    result: AiSandboxLiveDryRunClientResult,
) -> str | None:
    if result.status == AiSandboxLiveDryRunStatus.COMPLETED:
        return None
    return result.status.value


def _stop_reason_from_collector(
    result: AiSandboxLiveCollectorResult,
) -> str | None:
    if result.is_collected:
        return None
    codes = _validation_codes(result.validation)
    if "collector_mismatch" in codes:
        return AiSandboxOneRoundLiveShadowLoopStopReason.COLLECTOR_MISMATCH.value
    if "safety_marker_rejected" in codes:
        return AiSandboxOneRoundLiveShadowLoopStopReason.SAFETY_STOP.value
    if result.status in {
        AiSandboxLiveDryRunStatus.PROVIDER_ERROR,
        AiSandboxLiveDryRunStatus.TIMEOUT,
        AiSandboxLiveDryRunStatus.SAFETY_STOP,
    }:
        return result.status.value
    return AiSandboxOneRoundLiveShadowLoopStopReason.VALIDATION_REJECTED.value


def _synthetic_memory_stop(
    digest: AiSandboxLiveSyntheticMemoryDigest,
) -> str | None:
    if digest.budget_remaining < 0:
        return AiSandboxOneRoundLiveShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED.value
    status = _normalize_text((digest.log_metadata or {}).get("status"))
    if status == AiSandboxOneRoundLiveShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED.value:
        return status
    return None


def _proposal_safety_stop(
    proposal: AiSandboxLiveCollectedProposal,
) -> str | None:
    text_payload = {
        "summary": proposal.summary,
        "action_label": proposal.action_label,
        "rationale_summary": proposal.rationale_summary,
        "warnings": list(proposal.warnings),
    }
    return (
        AiSandboxOneRoundLiveShadowLoopStopReason.SAFETY_STOP.value
        if _scan_value_for_markers(text_payload)
        else None
    )


def _validation_codes(validation: Any) -> tuple[str, ...]:
    errors = getattr(validation, "errors", ())
    return tuple(str(getattr(error, "code", "")) for error in errors if getattr(error, "code", ""))


def _safe_metadata(metadata: Mapping[str, Any]) -> JsonObject:
    allowed = {
        "session_id",
        "actor_id",
        "role",
        "round_index",
        "state_version",
        "draft_count",
        "reviewed_count",
        "authoritative_count",
        "fingerprint",
        "status",
        "error_code",
        "context_fingerprint",
        "summary_fingerprint",
        "synthetic_memory_fingerprint",
        "memory_fingerprint",
        "proposal_fingerprint",
        "proposal_kind",
        "validation_status",
        "elapsed_ms",
        "warning_codes",
        "violation_codes",
        "file_count",
        "validation_codes",
    }
    return {str(key): value for key, value in metadata.items() if str(key) in allowed}


def _scan_request_for_markers(
    request: AiSandboxOneRoundLiveShadowLoopRequest,
) -> tuple[AiSandboxOneRoundLiveShadowLoopViolation, ...]:
    return _scan_value_for_markers(
        {
            "db_url": request.db_url,
            "session_id": request.session_id,
            "keeper_actor_id": request.keeper_actor_id,
            "player_actor_id": request.player_actor_id,
            "base_url": request.base_url,
            "output_dir": request.output_dir,
            "scenario_title": request.scenario_title,
            "scene_label": request.scene_label,
            "metadata": dict(request.metadata or {}),
        }
    )


def _scan_value_for_markers(
    value: Any,
) -> tuple[AiSandboxOneRoundLiveShadowLoopViolation, ...]:
    for path, text in _iter_text(value, root="value"):
        lowered = _strip_safe_boundary_phrases(text.casefold())
        if any(marker in lowered for marker in _RAW_OR_SECRET_MARKERS):
            return (
                _error(
                    "safety_marker_rejected",
                    "One-round live shadow loop input contains raw or secret markers.",
                    path,
                ),
            )
        if any(marker in lowered for marker in _DIRECT_OR_AUTONOMOUS_MARKERS):
            return (
                _error(
                    "direct_mutation_marker_rejected",
                    "One-round live shadow loop input cannot request mutation or autonomous behavior.",
                    path,
                ),
            )
        if any(marker in lowered for marker in _TABLE_LOOP_MARKERS):
            return (
                _error(
                    "table_loop_marker_rejected",
                    "One-round live shadow loop input cannot request table-loop behavior.",
                    path,
                ),
            )
    return ()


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
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, nested in enumerate(value):
            _collect_text(nested, root=f"{root}.{index}", items=items)
        return
    if isinstance(value, str):
        items.append((root, value))


def _strip_safe_boundary_phrases(value: str) -> str:
    normalized = value
    for phrase in _SAFE_BOUNDARY_PHRASES:
        normalized = normalized.replace(phrase, "")
    return normalized


def _is_localhost_url(value: str) -> bool:
    parsed = urlparse(value)
    host = (parsed.hostname or "").casefold()
    return parsed.scheme in {"http", "https"} and host in {
        "127.0.0.1",
        "localhost",
        "::1",
    }


def _normalize_metadata(value: Mapping[str, Any]) -> Mapping[str, str]:
    return {
        _normalize_text(key): _normalize_text(raw_value)
        for key, raw_value in value.items()
        if _normalize_text(key)
    }


def _normalize_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxOneRoundLiveShadowLoopViolation:
    return AiSandboxOneRoundLiveShadowLoopViolation(
        code=code,
        message=message,
        field=field,
    )
