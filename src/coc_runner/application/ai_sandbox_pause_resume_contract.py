from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePath
from typing import Any


JsonObject = dict[str, Any]

_MAX_LABEL_LENGTH = 180
_MAX_METADATA_ITEMS = 32
_MAX_METADATA_VALUE_LENGTH = 280


class AiSandboxPauseReason(StrEnum):
    USER_PAUSE = "user_pause"
    MAX_ROUNDS_REACHED = "max_rounds_reached"
    SAFETY_STOP = "safety_stop"
    PROVIDER_ERROR = "provider_error"
    TIMEOUT = "timeout"
    NEEDS_REVIEW = "needs_review"
    EXPORT_CHECKPOINT = "export_checkpoint"
    MANUAL_CHECKPOINT = "manual_checkpoint"


class AiSandboxResumeMode(StrEnum):
    FAKE_FULL_AUTO = "fake_full_auto"
    PROVIDER_BACKED_ONE_ROUND_MOCKED = "provider_backed_one_round_mocked"
    PROVIDER_REAL_MODE_FAKE_SERVER = "provider_real_mode_fake_server"
    MANUAL_PROVIDER_SMOKE_SKIPPED = "manual_provider_smoke_skipped"
    ARTIFACT_REPLAY_ONLY = "artifact_replay_only"


class AiSandboxResumeViolationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class AiSandboxResumeViolationCode(StrEnum):
    MISSING_CHECKPOINT_ID = "missing_checkpoint_id"
    MISSING_RUN_ID = "missing_run_id"
    MISSING_MANIFEST_ID = "missing_manifest_id"
    MISSING_HISTORY_ENTRY_ID = "missing_history_entry_id"
    MISSING_STATE_FINGERPRINT = "missing_state_fingerprint"
    MISSING_PAUSE_REASON = "missing_pause_reason"
    CHECKPOINT_NOT_AUTHORITATIVE_REQUIRED = "checkpoint_not_authoritative_required"
    CHECKPOINT_NOT_CANONICAL_SNAPSHOT_REQUIRED = "checkpoint_not_canonical_snapshot_required"
    CHECKPOINT_CANONICAL_MUTATION_REJECTED = "checkpoint_canonical_mutation_rejected"
    INVALID_CURSOR_ROUND_INDEX = "invalid_cursor_round_index"
    INVALID_CURSOR_ACTOR_ORDER_INDEX = "invalid_cursor_actor_order_index"
    MISSING_CURSOR_ACTOR_ID = "missing_cursor_actor_id"
    MISSING_CURSOR_FINGERPRINT = "missing_cursor_fingerprint"
    MISSING_REQUEST_ID = "missing_request_id"
    MISSING_CHECKPOINT_REF = "missing_checkpoint_ref"
    STATE_FINGERPRINT_MISMATCH = "state_fingerprint_mismatch"
    MISSING_EXPECTED_MANIFEST_FINGERPRINT = "missing_expected_manifest_fingerprint"
    SANDBOX_ONLY_ACK_REQUIRED = "sandbox_only_ack_required"
    NON_AUTHORITATIVE_ACK_REQUIRED = "non_authoritative_ack_required"
    NOT_PRODUCTION_SESSION_RESUME_ACK_REQUIRED = "not_production_session_resume_ack_required"
    PLAN_NOT_AUTHORITATIVE_REQUIRED = "plan_not_authoritative_required"
    PLAN_NOT_CANONICAL_SNAPSHOT_REQUIRED = "plan_not_canonical_snapshot_required"
    PLAN_CANONICAL_MUTATION_REJECTED = "plan_canonical_mutation_rejected"
    PLAN_REVIEW_HANDOFF_REQUIRED = "plan_review_handoff_required"
    INVALID_OUTPUT_DIR = "invalid_output_dir"
    PRODUCTION_DB_PATH_REJECTED = "production_db_path_rejected"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"
    PRODUCTION_MARKER_REJECTED = "production_marker_rejected"


@dataclass(frozen=True)
class AiSandboxActorCursor:
    round_index: int
    actor_order_index: int
    actor_id: str
    actor_role: str
    cursor_fingerprint: str
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        round_index: int,
        actor_order_index: int,
        actor_id: str,
        actor_role: str,
        cursor_fingerprint: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxActorCursor":
        return cls(
            round_index=int(round_index),
            actor_order_index=int(actor_order_index),
            actor_id=_normalize_required_text(actor_id),
            actor_role=_normalize_required_text(actor_role),
            cursor_fingerprint=_normalize_required_text(cursor_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "round_index": self.round_index,
            "actor_order_index": self.actor_order_index,
            "actor_id": self.actor_id,
            "actor_role": self.actor_role,
            "cursor_fingerprint": self.cursor_fingerprint,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxCheckpointSafetyScanSummary:
    scan_id: str
    checkpoint_id: str
    forbidden_marker_count: int
    misleading_wording_count: int
    passed: bool
    scanner_fingerprint: str
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        scan_id: str,
        checkpoint_id: str,
        forbidden_marker_count: int,
        misleading_wording_count: int,
        passed: bool,
        scanner_fingerprint: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxCheckpointSafetyScanSummary":
        return cls(
            scan_id=_normalize_required_text(scan_id),
            checkpoint_id=_normalize_required_text(checkpoint_id),
            forbidden_marker_count=int(forbidden_marker_count),
            misleading_wording_count=int(misleading_wording_count),
            passed=bool(passed),
            scanner_fingerprint=_normalize_required_text(scanner_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "scan_id": self.scan_id,
            "checkpoint_id": self.checkpoint_id,
            "forbidden_marker_count": self.forbidden_marker_count,
            "misleading_wording_count": self.misleading_wording_count,
            "passed": self.passed,
            "scanner_fingerprint": self.scanner_fingerprint,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxPauseCheckpointRef:
    checkpoint_id: str
    run_id: str
    manifest_id: str
    history_entry_id: str
    state_fingerprint: str
    pause_reason: AiSandboxPauseReason | None
    next_actor_cursor: AiSandboxActorCursor | None = None
    checkpoint_artifact_id: str | None = None
    created_at_label: str | None = None
    safety_scan_summary: AiSandboxCheckpointSafetyScanSummary | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    not_canonical_session_snapshot: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        checkpoint_id: str,
        run_id: str,
        manifest_id: str,
        history_entry_id: str,
        state_fingerprint: str,
        pause_reason: AiSandboxPauseReason | str | None,
        next_actor_cursor: AiSandboxActorCursor | None = None,
        checkpoint_artifact_id: str | None = None,
        created_at_label: str | None = None,
        safety_scan_summary: AiSandboxCheckpointSafetyScanSummary | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        not_canonical_session_snapshot: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxPauseCheckpointRef":
        return cls(
            checkpoint_id=_normalize_required_text(checkpoint_id),
            run_id=_normalize_required_text(run_id),
            manifest_id=_normalize_required_text(manifest_id),
            history_entry_id=_normalize_required_text(history_entry_id),
            state_fingerprint=_normalize_required_text(state_fingerprint),
            pause_reason=_coerce_pause_reason(pause_reason),
            next_actor_cursor=next_actor_cursor,
            checkpoint_artifact_id=_normalize_optional_text(checkpoint_artifact_id),
            created_at_label=_normalize_optional_text(created_at_label),
            safety_scan_summary=safety_scan_summary,
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            not_canonical_session_snapshot=bool(not_canonical_session_snapshot),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "checkpoint_id": self.checkpoint_id,
            "run_id": self.run_id,
            "manifest_id": self.manifest_id,
            "history_entry_id": self.history_entry_id,
            "state_fingerprint": self.state_fingerprint,
            "next_actor_cursor": (
                self.next_actor_cursor.to_payload() if self.next_actor_cursor else None
            ),
            "pause_reason": self.pause_reason.value if self.pause_reason else None,
            "checkpoint_artifact_id": self.checkpoint_artifact_id,
            "created_at_label": self.created_at_label,
            "safety_scan_summary": (
                self.safety_scan_summary.to_payload() if self.safety_scan_summary else None
            ),
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "not_canonical_session_snapshot": self.not_canonical_session_snapshot,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxResumeRequest:
    request_id: str
    checkpoint_ref: AiSandboxPauseCheckpointRef | None
    resume_mode: AiSandboxResumeMode | None
    expected_state_fingerprint: str
    expected_manifest_fingerprint: str
    output_dir: str | None = None
    requested_by: str | None = None
    metadata: Mapping[str, str] | None = None
    sandbox_only_ack: bool = False
    non_authoritative_ack: bool = False
    not_production_session_resume_ack: bool = False

    @classmethod
    def build(
        cls,
        *,
        request_id: str,
        checkpoint_ref: AiSandboxPauseCheckpointRef | None,
        resume_mode: AiSandboxResumeMode | str | None,
        expected_state_fingerprint: str,
        expected_manifest_fingerprint: str,
        output_dir: str | None = None,
        requested_by: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        sandbox_only_ack: bool = False,
        non_authoritative_ack: bool = False,
        not_production_session_resume_ack: bool = False,
    ) -> "AiSandboxResumeRequest":
        return cls(
            request_id=_normalize_required_text(request_id),
            checkpoint_ref=checkpoint_ref,
            resume_mode=_coerce_resume_mode(resume_mode),
            expected_state_fingerprint=_normalize_required_text(expected_state_fingerprint),
            expected_manifest_fingerprint=_normalize_required_text(
                expected_manifest_fingerprint
            ),
            output_dir=_normalize_optional_text(output_dir, _MAX_METADATA_VALUE_LENGTH),
            requested_by=_normalize_optional_text(requested_by),
            metadata=_normalize_metadata(metadata or {}),
            sandbox_only_ack=bool(sandbox_only_ack),
            non_authoritative_ack=bool(non_authoritative_ack),
            not_production_session_resume_ack=bool(not_production_session_resume_ack),
        )

    def to_payload(self) -> JsonObject:
        return {
            "request_id": self.request_id,
            "checkpoint_ref": self.checkpoint_ref.to_payload() if self.checkpoint_ref else None,
            "resume_mode": self.resume_mode.value if self.resume_mode else None,
            "expected_state_fingerprint": self.expected_state_fingerprint,
            "expected_manifest_fingerprint": self.expected_manifest_fingerprint,
            "output_dir": self.output_dir,
            "requested_by": self.requested_by,
            "metadata": dict(self.metadata or {}),
            "sandbox_only_ack": self.sandbox_only_ack,
            "non_authoritative_ack": self.non_authoritative_ack,
            "not_production_session_resume_ack": self.not_production_session_resume_ack,
        }


@dataclass(frozen=True)
class AiSandboxResumePlan:
    plan_id: str
    request_id: str
    run_id: str
    resume_mode: AiSandboxResumeMode
    checkpoint_id: str
    state_fingerprint: str
    manifest_id: str
    history_entry_id: str
    warnings: tuple[str, ...]
    plan_fingerprint: str
    next_actor_cursor: AiSandboxActorCursor | None = None
    replay_export_id: str | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    not_canonical_session_snapshot: bool = True
    canonical_state_mutated: bool = False
    requires_human_review_for_handoff: bool = True

    @classmethod
    def build(
        cls,
        *,
        plan_id: str,
        request_id: str,
        run_id: str,
        resume_mode: AiSandboxResumeMode | str,
        checkpoint_id: str,
        state_fingerprint: str,
        manifest_id: str,
        history_entry_id: str,
        warnings: Sequence[Any] = (),
        plan_fingerprint: str = "",
        next_actor_cursor: AiSandboxActorCursor | None = None,
        replay_export_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        not_canonical_session_snapshot: bool = True,
        canonical_state_mutated: bool = False,
        requires_human_review_for_handoff: bool = True,
    ) -> "AiSandboxResumePlan":
        return cls(
            plan_id=_normalize_required_text(plan_id),
            request_id=_normalize_required_text(request_id),
            run_id=_normalize_required_text(run_id),
            resume_mode=_coerce_resume_mode(resume_mode) or AiSandboxResumeMode.ARTIFACT_REPLAY_ONLY,
            checkpoint_id=_normalize_required_text(checkpoint_id),
            next_actor_cursor=next_actor_cursor,
            state_fingerprint=_normalize_required_text(state_fingerprint),
            manifest_id=_normalize_required_text(manifest_id),
            history_entry_id=_normalize_required_text(history_entry_id),
            replay_export_id=_normalize_optional_text(replay_export_id),
            warnings=_normalize_text_tuple(warnings),
            plan_fingerprint=_normalize_required_text(plan_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            not_canonical_session_snapshot=bool(not_canonical_session_snapshot),
            canonical_state_mutated=bool(canonical_state_mutated),
            requires_human_review_for_handoff=bool(requires_human_review_for_handoff),
        )

    def to_payload(self) -> JsonObject:
        return {
            "plan_id": self.plan_id,
            "request_id": self.request_id,
            "run_id": self.run_id,
            "resume_mode": self.resume_mode.value,
            "checkpoint_id": self.checkpoint_id,
            "next_actor_cursor": (
                self.next_actor_cursor.to_payload() if self.next_actor_cursor else None
            ),
            "state_fingerprint": self.state_fingerprint,
            "manifest_id": self.manifest_id,
            "history_entry_id": self.history_entry_id,
            "replay_export_id": self.replay_export_id,
            "warnings": list(self.warnings),
            "plan_fingerprint": self.plan_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "not_canonical_session_snapshot": self.not_canonical_session_snapshot,
            "canonical_state_mutated": self.canonical_state_mutated,
            "requires_human_review_for_handoff": self.requires_human_review_for_handoff,
        }


@dataclass(frozen=True)
class AiSandboxResumeValidationViolation:
    code: AiSandboxResumeViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxResumeViolationSeverity = AiSandboxResumeViolationSeverity.ERROR

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxResumeValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxResumeValidationViolation, ...]
    warnings: tuple[AiSandboxResumeValidationViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None

    @property
    def errors(self) -> tuple[AiSandboxResumeValidationViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
        }


class AiSandboxPauseResumePolicy:
    def validate_checkpoint(
        self,
        checkpoint: AiSandboxPauseCheckpointRef,
    ) -> AiSandboxResumeValidationResult:
        errors: list[AiSandboxResumeValidationViolation] = []
        _validate_checkpoint_required_fields(checkpoint, errors)
        _validate_checkpoint_authority_flags(checkpoint, errors)
        _validate_cursor(checkpoint.next_actor_cursor, errors)
        _validate_marker_fields(_checkpoint_marker_fields(checkpoint), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(checkpoint.metadata or {}),
        )

    def validate_resume_request(
        self,
        request: AiSandboxResumeRequest,
    ) -> AiSandboxResumeValidationResult:
        errors: list[AiSandboxResumeValidationViolation] = []
        _validate_request_required_fields(request, errors)
        if request.checkpoint_ref is not None:
            checkpoint_result = self.validate_checkpoint(request.checkpoint_ref)
            errors.extend(checkpoint_result.violations)
            if (
                request.expected_state_fingerprint
                != request.checkpoint_ref.state_fingerprint
            ):
                errors.append(
                    _error(
                        AiSandboxResumeViolationCode.STATE_FINGERPRINT_MISMATCH,
                        "expected_state_fingerprint must match checkpoint state_fingerprint.",
                        "expected_state_fingerprint",
                    )
                )
        _validate_resume_request_acks(request, errors)
        _validate_output_dir(request.output_dir, errors)
        _validate_marker_fields(_request_marker_fields(request), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(request.metadata or {}),
        )

    def validate_resume_plan(
        self,
        plan: AiSandboxResumePlan,
    ) -> AiSandboxResumeValidationResult:
        return _validate_plan(plan)

    def build_resume_plan(
        self,
        request: AiSandboxResumeRequest,
    ) -> AiSandboxResumePlan | AiSandboxResumeValidationResult:
        validation = self.validate_resume_request(request)
        if not validation.is_valid or request.checkpoint_ref is None or request.resume_mode is None:
            return validation
        checkpoint = request.checkpoint_ref
        plan = AiSandboxResumePlan.build(
            plan_id=f"resume-plan-{request.request_id}",
            request_id=request.request_id,
            run_id=checkpoint.run_id,
            resume_mode=request.resume_mode,
            checkpoint_id=checkpoint.checkpoint_id,
            next_actor_cursor=checkpoint.next_actor_cursor,
            state_fingerprint=checkpoint.state_fingerprint,
            manifest_id=checkpoint.manifest_id,
            history_entry_id=checkpoint.history_entry_id,
            replay_export_id=_normalize_optional_text(
                (request.metadata or {}).get("replay_export_id")
            ),
            warnings=(),
            plan_fingerprint="",
            metadata={
                "source": "ai_sandbox_pause_resume_contract",
                "expected_manifest_fingerprint": request.expected_manifest_fingerprint,
            },
            not_authoritative=True,
            not_canonical_session_snapshot=True,
            canonical_state_mutated=False,
            requires_human_review_for_handoff=True,
        )
        plan_fingerprint = self.compute_resume_plan_fingerprint(plan)
        return AiSandboxResumePlan.build(
            plan_id=plan.plan_id,
            request_id=plan.request_id,
            run_id=plan.run_id,
            resume_mode=plan.resume_mode,
            checkpoint_id=plan.checkpoint_id,
            next_actor_cursor=plan.next_actor_cursor,
            state_fingerprint=plan.state_fingerprint,
            manifest_id=plan.manifest_id,
            history_entry_id=plan.history_entry_id,
            replay_export_id=plan.replay_export_id,
            warnings=plan.warnings,
            plan_fingerprint=plan_fingerprint,
            metadata=plan.metadata,
            not_authoritative=True,
            not_canonical_session_snapshot=True,
            canonical_state_mutated=False,
            requires_human_review_for_handoff=True,
        )

    def compute_checkpoint_fingerprint(
        self,
        checkpoint: AiSandboxPauseCheckpointRef,
    ) -> str:
        return stable_fingerprint(checkpoint.to_payload())

    def compute_resume_plan_fingerprint(self, plan: AiSandboxResumePlan) -> str:
        payload = plan.to_payload()
        payload["plan_fingerprint"] = ""
        return stable_fingerprint(payload)


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate_checkpoint_required_fields(
    checkpoint: AiSandboxPauseCheckpointRef,
    errors: list[AiSandboxResumeValidationViolation],
) -> None:
    required = (
        (
            checkpoint.checkpoint_id,
            AiSandboxResumeViolationCode.MISSING_CHECKPOINT_ID,
            "checkpoint_id is required.",
            "checkpoint_id",
        ),
        (
            checkpoint.run_id,
            AiSandboxResumeViolationCode.MISSING_RUN_ID,
            "run_id is required.",
            "run_id",
        ),
        (
            checkpoint.manifest_id,
            AiSandboxResumeViolationCode.MISSING_MANIFEST_ID,
            "manifest_id is required.",
            "manifest_id",
        ),
        (
            checkpoint.history_entry_id,
            AiSandboxResumeViolationCode.MISSING_HISTORY_ENTRY_ID,
            "history_entry_id is required.",
            "history_entry_id",
        ),
        (
            checkpoint.state_fingerprint,
            AiSandboxResumeViolationCode.MISSING_STATE_FINGERPRINT,
            "state_fingerprint is required.",
            "state_fingerprint",
        ),
    )
    for value, code, message, field in required:
        if not value:
            errors.append(_error(code, message, field))
    if checkpoint.pause_reason is None:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.MISSING_PAUSE_REASON,
                "pause_reason is required.",
                "pause_reason",
            )
        )


def _validate_checkpoint_authority_flags(
    checkpoint: AiSandboxPauseCheckpointRef,
    errors: list[AiSandboxResumeValidationViolation],
) -> None:
    if not checkpoint.not_authoritative:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.CHECKPOINT_NOT_AUTHORITATIVE_REQUIRED,
                "Checkpoint must remain not_authoritative=True.",
                "not_authoritative",
            )
        )
    if not checkpoint.not_canonical_session_snapshot:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.CHECKPOINT_NOT_CANONICAL_SNAPSHOT_REQUIRED,
                "Checkpoint is not a canonical session snapshot.",
                "not_canonical_session_snapshot",
            )
        )
    if checkpoint.canonical_state_mutated:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.CHECKPOINT_CANONICAL_MUTATION_REJECTED,
                "Checkpoint cannot mutate canonical state.",
                "canonical_state_mutated",
            )
        )


def _validate_cursor(
    cursor: AiSandboxActorCursor | None,
    errors: list[AiSandboxResumeValidationViolation],
) -> None:
    if cursor is None:
        return
    if cursor.round_index < 0:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.INVALID_CURSOR_ROUND_INDEX,
                "Cursor round_index must be greater than or equal to zero.",
                "next_actor_cursor.round_index",
            )
        )
    if cursor.actor_order_index < 0:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.INVALID_CURSOR_ACTOR_ORDER_INDEX,
                "Cursor actor_order_index must be greater than or equal to zero.",
                "next_actor_cursor.actor_order_index",
            )
        )
    if not cursor.actor_id:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.MISSING_CURSOR_ACTOR_ID,
                "Cursor actor_id is required.",
                "next_actor_cursor.actor_id",
            )
        )
    if not cursor.cursor_fingerprint:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.MISSING_CURSOR_FINGERPRINT,
                "Cursor fingerprint is required.",
                "next_actor_cursor.cursor_fingerprint",
            )
        )


def _validate_request_required_fields(
    request: AiSandboxResumeRequest,
    errors: list[AiSandboxResumeValidationViolation],
) -> None:
    if not request.request_id:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.MISSING_REQUEST_ID,
                "request_id is required.",
                "request_id",
            )
        )
    if request.checkpoint_ref is None:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.MISSING_CHECKPOINT_REF,
                "checkpoint_ref is required.",
                "checkpoint_ref",
            )
        )
    if not request.expected_manifest_fingerprint:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.MISSING_EXPECTED_MANIFEST_FINGERPRINT,
                "expected_manifest_fingerprint is required.",
                "expected_manifest_fingerprint",
            )
        )


def _validate_resume_request_acks(
    request: AiSandboxResumeRequest,
    errors: list[AiSandboxResumeValidationViolation],
) -> None:
    required_flags = (
        (
            request.sandbox_only_ack,
            AiSandboxResumeViolationCode.SANDBOX_ONLY_ACK_REQUIRED,
            "sandbox_only_ack is required.",
            "sandbox_only_ack",
        ),
        (
            request.non_authoritative_ack,
            AiSandboxResumeViolationCode.NON_AUTHORITATIVE_ACK_REQUIRED,
            "non_authoritative_ack is required.",
            "non_authoritative_ack",
        ),
        (
            request.not_production_session_resume_ack,
            AiSandboxResumeViolationCode.NOT_PRODUCTION_SESSION_RESUME_ACK_REQUIRED,
            "not_production_session_resume_ack is required.",
            "not_production_session_resume_ack",
        ),
    )
    for enabled, code, message, field in required_flags:
        if not enabled:
            errors.append(_error(code, message, field))


def _validate_output_dir(
    output_dir: str | None,
    errors: list[AiSandboxResumeValidationViolation],
) -> None:
    if output_dir is None:
        return
    normalized = output_dir.replace("\\", "/")
    if _contains_production_db_marker(normalized.casefold()):
        errors.append(
            _error(
                AiSandboxResumeViolationCode.PRODUCTION_DB_PATH_REJECTED,
                "Production DB path is forbidden.",
                "output_dir",
            )
        )
    if not _safe_output_path(normalized):
        errors.append(
            _error(
                AiSandboxResumeViolationCode.INVALID_OUTPUT_DIR,
                "output_dir must be a safe relative tmp or build-artifacts path.",
                "output_dir",
            )
        )


def _validate_plan(plan: AiSandboxResumePlan) -> AiSandboxResumeValidationResult:
    errors: list[AiSandboxResumeValidationViolation] = []
    if not plan.not_authoritative:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.PLAN_NOT_AUTHORITATIVE_REQUIRED,
                "Resume plan must remain not_authoritative=True.",
                "not_authoritative",
            )
        )
    if not plan.not_canonical_session_snapshot:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.PLAN_NOT_CANONICAL_SNAPSHOT_REQUIRED,
                "Resume plan is not a canonical session snapshot.",
                "not_canonical_session_snapshot",
            )
        )
    if plan.canonical_state_mutated:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.PLAN_CANONICAL_MUTATION_REJECTED,
                "Resume plan cannot mutate canonical state.",
                "canonical_state_mutated",
            )
        )
    if not plan.requires_human_review_for_handoff:
        errors.append(
            _error(
                AiSandboxResumeViolationCode.PLAN_REVIEW_HANDOFF_REQUIRED,
                "Resume plan requires human review for handoff.",
                "requires_human_review_for_handoff",
            )
        )
    _validate_marker_fields(_plan_marker_fields(plan), errors)
    return _validation_result(errors, sanitized_metadata=_sanitized_metadata(plan.metadata or {}))


def _checkpoint_marker_fields(
    checkpoint: AiSandboxPauseCheckpointRef,
) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("checkpoint_id", checkpoint.checkpoint_id),
        ("run_id", checkpoint.run_id),
        ("manifest_id", checkpoint.manifest_id),
        ("history_entry_id", checkpoint.history_entry_id),
        ("checkpoint_artifact_id", checkpoint.checkpoint_artifact_id or ""),
        *_metadata_fields("metadata", checkpoint.metadata or {}),
    ]
    if checkpoint.next_actor_cursor is not None:
        fields.extend(
            (
                ("next_actor_cursor.actor_id", checkpoint.next_actor_cursor.actor_id),
                ("next_actor_cursor.actor_role", checkpoint.next_actor_cursor.actor_role),
                *_metadata_fields(
                    "next_actor_cursor.metadata",
                    checkpoint.next_actor_cursor.metadata or {},
                ),
            )
        )
    if checkpoint.safety_scan_summary is not None:
        fields.extend(
            _metadata_fields(
                "safety_scan_summary.metadata",
                checkpoint.safety_scan_summary.metadata or {},
            )
        )
    return tuple(fields)


def _request_marker_fields(request: AiSandboxResumeRequest) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("request_id", request.request_id),
        ("output_dir", request.output_dir or ""),
        ("requested_by", request.requested_by or ""),
        *_metadata_fields("metadata", request.metadata or {}),
    ]
    if request.checkpoint_ref is not None:
        fields.extend(_checkpoint_marker_fields(request.checkpoint_ref))
    return tuple(fields)


def _plan_marker_fields(plan: AiSandboxResumePlan) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("plan_id", plan.plan_id),
        ("request_id", plan.request_id),
        ("run_id", plan.run_id),
        ("manifest_id", plan.manifest_id),
        ("history_entry_id", plan.history_entry_id),
        ("replay_export_id", plan.replay_export_id or ""),
        *_metadata_fields("metadata", plan.metadata or {}),
    ]
    if plan.next_actor_cursor is not None:
        fields.extend(
            (
                ("next_actor_cursor.actor_id", plan.next_actor_cursor.actor_id),
                ("next_actor_cursor.actor_role", plan.next_actor_cursor.actor_role),
                *_metadata_fields(
                    "next_actor_cursor.metadata",
                    plan.next_actor_cursor.metadata or {},
                ),
            )
        )
    return tuple(fields)


def _validate_marker_fields(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxResumeValidationViolation],
) -> None:
    for field, value in fields:
        lowered = value.casefold()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxResumeViolationCode.RAW_MARKER_REJECTED,
                    "Raw context/provider/model/session markers are forbidden.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxResumeViolationCode.SECRET_MARKER_REJECTED,
                    "Private or secret markers are forbidden.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxResumeViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Authoritative or canonical mutation markers are forbidden.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxResumeViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
                    "Review enqueue, approve, or table-loop markers are forbidden.",
                    field,
                )
            )
        if _contains_production_marker(lowered):
            errors.append(
                _error(
                    AiSandboxResumeViolationCode.PRODUCTION_MARKER_REJECTED,
                    "Production/autonomous wording markers are forbidden.",
                    field,
                )
            )
        if _contains_production_db_marker(lowered):
            errors.append(
                _error(
                    AiSandboxResumeViolationCode.PRODUCTION_DB_PATH_REJECTED,
                    "Production DB path is forbidden.",
                    field,
                )
            )


def _safe_output_path(path: str) -> bool:
    if not path:
        return False
    if ":" in path:
        return False
    if path.startswith("/"):
        return path.startswith("/build-artifacts/") or path.startswith("/tmp/")
    parts = PurePath(path).parts
    if ".." in parts:
        return False
    return (
        path == "tmp"
        or path.startswith("tmp/")
        or path == "build-artifacts"
        or path.startswith("build-artifacts/")
    )


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> list[tuple[str, str]]:
    return [(f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items()]


def _sanitized_metadata(metadata: Mapping[str, str]) -> Mapping[str, str]:
    return {
        key: value
        for key, value in metadata.items()
        if not _unsafe_text(f"{key} {value}".casefold())
    }


def _unsafe_text(value: str) -> bool:
    return (
        _contains_raw_marker(value)
        or _contains_secret_marker(value)
        or _contains_authoritative_marker(value)
        or _contains_review_or_table_loop_marker(value)
        or _contains_production_marker(value)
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
        marker.casefold() in value
        for marker in (
            "private_notes",
            "secret_state_refs",
            "AI_PLAYER_SECRET_MARKER",
        )
    )


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "authoritative_apply",
            "authoritative action",
            "canonical mutation",
            "canonical_state_mutated=true",
        )
    )


def _contains_review_or_table_loop_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "enqueue_review",
            "approve_action",
            "table_loop",
        )
    )


def _contains_production_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "production ai enabled",
            "autonomous canonical",
            "canonical progression",
        )
    )


def _contains_production_db_marker(value: str) -> bool:
    return "data/coc_runner.db" in value.replace("\\", "/")


def _normalize_required_text(value: Any, max_length: int = _MAX_LABEL_LENGTH) -> str:
    return str(value or "").strip()[:max_length]


def _normalize_optional_text(value: Any, max_length: int = _MAX_LABEL_LENGTH) -> str | None:
    normalized = str(value).strip()[:max_length] if value is not None else ""
    return normalized or None


def _normalize_text_tuple(
    values: Sequence[Any],
    max_length: int = _MAX_LABEL_LENGTH,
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
    for key, value in list(metadata.items())[:_MAX_METADATA_ITEMS]:
        normalized_key = str(key).strip()[:_MAX_LABEL_LENGTH]
        if not normalized_key:
            continue
        normalized[normalized_key] = str(value).strip()[:_MAX_METADATA_VALUE_LENGTH]
    return normalized


def _coerce_pause_reason(
    value: AiSandboxPauseReason | str | None,
) -> AiSandboxPauseReason | None:
    if value is None:
        return None
    return value if isinstance(value, AiSandboxPauseReason) else AiSandboxPauseReason(str(value))


def _coerce_resume_mode(
    value: AiSandboxResumeMode | str | None,
) -> AiSandboxResumeMode | None:
    if value is None:
        return None
    return value if isinstance(value, AiSandboxResumeMode) else AiSandboxResumeMode(str(value))


def _error(
    code: AiSandboxResumeViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxResumeValidationViolation:
    return AiSandboxResumeValidationViolation(
        code=code,
        message=message,
        field=field,
    )


def _validation_result(
    errors: Sequence[AiSandboxResumeValidationViolation],
    *,
    sanitized_metadata: Mapping[str, str],
) -> AiSandboxResumeValidationResult:
    return AiSandboxResumeValidationResult(
        is_valid=not errors,
        violations=tuple(errors),
        sanitized_metadata=sanitized_metadata,
    )
