from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_replay_export_contract import stable_fingerprint


JsonObject = dict[str, Any]

_MAX_LABEL_LENGTH = 180
_MAX_METADATA_ITEMS = 32
_MAX_METADATA_VALUE_LENGTH = 280


class AiSandboxReviewHandoffCandidateKind(StrEnum):
    TIMELINE_EVENT = "timeline_event"
    PROPOSED_CONSEQUENCE = "proposed_consequence"
    ARTIFACT_REF = "artifact_ref"
    REPLAY_FRAME = "replay_frame"
    OBSERVER_REPORT = "observer_report"


class AiSandboxReviewHandoffPackageKind(StrEnum):
    REVIEW_READY_ARTIFACT = "review_ready_artifact"
    OBSERVER_REVIEW_HANDOFF = "observer_review_handoff"
    SAFE_FAILURE_HANDOFF = "safe_failure_handoff"


class AiSandboxReviewHandoffViolationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class AiSandboxReviewHandoffViolationCode(StrEnum):
    MISSING_PACKAGE_ID = "missing_package_id"
    MISSING_RUN_ID = "missing_run_id"
    MISSING_MANIFEST_ID = "missing_manifest_id"
    MISSING_PACKAGE_KIND = "missing_package_kind"
    MISSING_CANDIDATES = "missing_candidates"
    DUPLICATE_CANDIDATE_ID = "duplicate_candidate_id"
    MISSING_CANDIDATE_ID = "missing_candidate_id"
    MISSING_CANDIDATE_KIND = "missing_candidate_kind"
    MISSING_CANDIDATE_EVIDENCE_REF = "missing_candidate_evidence_ref"
    CANDIDATE_NOT_AUTHORITATIVE_REQUIRED = "candidate_not_authoritative_required"
    CANDIDATE_CANONICAL_MUTATION_REJECTED = "candidate_canonical_mutation_rejected"
    CANDIDATE_EVIDENCE_ONLY_REQUIRED = "candidate_evidence_only_required"
    BEHAVIOR_MEMORY_UPDATE_REJECTED = "behavior_memory_update_rejected"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    PACKAGE_NOT_AUTHORITATIVE_REQUIRED = "package_not_authoritative_required"
    CANONICAL_MUTATION_REJECTED = "canonical_mutation_rejected"
    DRAFT_ACTION_CREATION_REJECTED = "draft_action_creation_rejected"
    REVIEWED_ACTION_CREATION_REJECTED = "reviewed_action_creation_rejected"
    AUTHORITATIVE_ACTION_CREATION_REJECTED = "authoritative_action_creation_rejected"
    REVIEW_ENQUEUE_REJECTED = "review_enqueue_rejected"
    DB_WRITE_REJECTED = "db_write_rejected"
    TABLE_LOOP_REJECTED = "table_loop_rejected"
    AUTO_APPROVE_REJECTED = "auto_approve_rejected"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"
    PRODUCTION_MARKER_REJECTED = "production_marker_rejected"


@dataclass(frozen=True)
class AiSandboxReviewHandoffCandidateRef:
    candidate_id: str
    candidate_kind: AiSandboxReviewHandoffCandidateKind | None
    summary_fingerprint: str
    artifact_id: str | None = None
    timeline_event_id: str | None = None
    consequence_id: str | None = None
    replay_frame_id: str | None = None
    risk_level: str | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    evidence_only: bool = True
    affects_behavior_memory: bool = False

    @classmethod
    def build(
        cls,
        *,
        candidate_id: str,
        candidate_kind: AiSandboxReviewHandoffCandidateKind | str | None,
        summary_fingerprint: str,
        artifact_id: str | None = None,
        timeline_event_id: str | None = None,
        consequence_id: str | None = None,
        replay_frame_id: str | None = None,
        risk_level: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
        evidence_only: bool = True,
        affects_behavior_memory: bool = False,
    ) -> "AiSandboxReviewHandoffCandidateRef":
        return cls(
            candidate_id=_normalize_required_text(candidate_id),
            candidate_kind=_coerce_candidate_kind(candidate_kind),
            artifact_id=_normalize_optional_text(artifact_id),
            timeline_event_id=_normalize_optional_text(timeline_event_id),
            consequence_id=_normalize_optional_text(consequence_id),
            replay_frame_id=_normalize_optional_text(replay_frame_id),
            summary_fingerprint=_normalize_required_text(summary_fingerprint),
            risk_level=_normalize_optional_text(risk_level),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
            evidence_only=bool(evidence_only),
            affects_behavior_memory=bool(affects_behavior_memory),
        )

    def to_payload(self) -> JsonObject:
        return {
            "candidate_id": self.candidate_id,
            "candidate_kind": self.candidate_kind.value if self.candidate_kind else None,
            "artifact_id": self.artifact_id,
            "timeline_event_id": self.timeline_event_id,
            "consequence_id": self.consequence_id,
            "replay_frame_id": self.replay_frame_id,
            "summary_fingerprint": self.summary_fingerprint,
            "risk_level": self.risk_level,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "evidence_only": self.evidence_only,
            "affects_behavior_memory": self.affects_behavior_memory,
        }


@dataclass(frozen=True, kw_only=True)
class AiSandboxReviewHandoffPackage:
    package_id: str
    run_id: str
    source_manifest_id: str
    package_kind: AiSandboxReviewHandoffPackageKind | None
    candidate_refs: tuple[AiSandboxReviewHandoffCandidateRef, ...]
    handoff_fingerprint: str
    source_history_entry_id: str | None = None
    replay_package_id: str | None = None
    export_package_id: str | None = None
    metadata: Mapping[str, str] | None = None
    requires_human_review: bool = True
    creates_draft_action: bool = False
    creates_reviewed_action: bool = False
    creates_authoritative_action: bool = False
    review_enqueued: bool = False
    canonical_state_mutated: bool = False
    not_authoritative: bool = True
    db_written: bool = False
    table_loop_used: bool = False
    auto_approved: bool = False
    ignored_outputs_affect_behavior_memory: bool = False

    @classmethod
    def build(
        cls,
        *,
        package_id: str,
        run_id: str,
        source_manifest_id: str,
        package_kind: AiSandboxReviewHandoffPackageKind | str | None,
        candidate_refs: Sequence[AiSandboxReviewHandoffCandidateRef],
        handoff_fingerprint: str,
        source_history_entry_id: str | None = None,
        replay_package_id: str | None = None,
        export_package_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        requires_human_review: bool = True,
        creates_draft_action: bool = False,
        creates_reviewed_action: bool = False,
        creates_authoritative_action: bool = False,
        review_enqueued: bool = False,
        canonical_state_mutated: bool = False,
        not_authoritative: bool = True,
        db_written: bool = False,
        table_loop_used: bool = False,
        auto_approved: bool = False,
        ignored_outputs_affect_behavior_memory: bool = False,
    ) -> "AiSandboxReviewHandoffPackage":
        return cls(
            package_id=_normalize_required_text(package_id),
            run_id=_normalize_required_text(run_id),
            source_manifest_id=_normalize_required_text(source_manifest_id),
            source_history_entry_id=_normalize_optional_text(source_history_entry_id),
            replay_package_id=_normalize_optional_text(replay_package_id),
            export_package_id=_normalize_optional_text(export_package_id),
            package_kind=_coerce_package_kind(package_kind),
            candidate_refs=tuple(candidate_refs),
            handoff_fingerprint=_normalize_required_text(handoff_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            requires_human_review=bool(requires_human_review),
            creates_draft_action=bool(creates_draft_action),
            creates_reviewed_action=bool(creates_reviewed_action),
            creates_authoritative_action=bool(creates_authoritative_action),
            review_enqueued=bool(review_enqueued),
            canonical_state_mutated=bool(canonical_state_mutated),
            not_authoritative=bool(not_authoritative),
            db_written=bool(db_written),
            table_loop_used=bool(table_loop_used),
            auto_approved=bool(auto_approved),
            ignored_outputs_affect_behavior_memory=bool(
                ignored_outputs_affect_behavior_memory
            ),
        )

    def to_payload(self) -> JsonObject:
        return {
            "package_id": self.package_id,
            "run_id": self.run_id,
            "source_manifest_id": self.source_manifest_id,
            "source_history_entry_id": self.source_history_entry_id,
            "replay_package_id": self.replay_package_id,
            "export_package_id": self.export_package_id,
            "package_kind": self.package_kind.value if self.package_kind else None,
            "candidate_refs": [
                candidate.to_payload() for candidate in self.candidate_refs
            ],
            "handoff_fingerprint": self.handoff_fingerprint,
            "metadata": dict(self.metadata or {}),
            "requires_human_review": self.requires_human_review,
            "creates_draft_action": self.creates_draft_action,
            "creates_reviewed_action": self.creates_reviewed_action,
            "creates_authoritative_action": self.creates_authoritative_action,
            "review_enqueued": self.review_enqueued,
            "canonical_state_mutated": self.canonical_state_mutated,
            "not_authoritative": self.not_authoritative,
            "db_written": self.db_written,
            "table_loop_used": self.table_loop_used,
            "auto_approved": self.auto_approved,
            "ignored_outputs_affect_behavior_memory": (
                self.ignored_outputs_affect_behavior_memory
            ),
        }


@dataclass(frozen=True)
class AiSandboxReviewHandoffValidationViolation:
    code: AiSandboxReviewHandoffViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxReviewHandoffViolationSeverity = (
        AiSandboxReviewHandoffViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxReviewHandoffValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxReviewHandoffValidationViolation, ...]
    warnings: tuple[AiSandboxReviewHandoffValidationViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None

    @property
    def errors(self) -> tuple[AiSandboxReviewHandoffValidationViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
        }


class AiSandboxReviewHandoffPolicy:
    def validate_package(
        self,
        package: AiSandboxReviewHandoffPackage,
    ) -> AiSandboxReviewHandoffValidationResult:
        errors: list[AiSandboxReviewHandoffValidationViolation] = []
        _validate_package_required_fields(package, errors)
        _validate_candidates(package, errors)
        _validate_package_boundary_flags(package, errors)
        _validate_marker_fields(_package_marker_fields(package), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(package.metadata or {}),
        )

    def compute_handoff_fingerprint(
        self,
        package: AiSandboxReviewHandoffPackage,
    ) -> str:
        payload = package.to_payload()
        payload["handoff_fingerprint"] = ""
        return stable_fingerprint(payload)


def _validate_package_required_fields(
    package: AiSandboxReviewHandoffPackage,
    errors: list[AiSandboxReviewHandoffValidationViolation],
) -> None:
    if not package.package_id:
        errors.append(_error(AiSandboxReviewHandoffViolationCode.MISSING_PACKAGE_ID, "package_id is required.", "package_id"))
    if not package.run_id:
        errors.append(_error(AiSandboxReviewHandoffViolationCode.MISSING_RUN_ID, "run_id is required.", "run_id"))
    if not package.source_manifest_id:
        errors.append(
            _error(
                AiSandboxReviewHandoffViolationCode.MISSING_MANIFEST_ID,
                "source_manifest_id is required.",
                "source_manifest_id",
            )
        )
    if package.package_kind is None:
        errors.append(
            _error(
                AiSandboxReviewHandoffViolationCode.MISSING_PACKAGE_KIND,
                "package_kind is required.",
                "package_kind",
            )
        )
    if not package.candidate_refs:
        errors.append(
            _error(
                AiSandboxReviewHandoffViolationCode.MISSING_CANDIDATES,
                "At least one handoff candidate is required.",
                "candidate_refs",
            )
        )


def _validate_candidates(
    package: AiSandboxReviewHandoffPackage,
    errors: list[AiSandboxReviewHandoffValidationViolation],
) -> None:
    seen: set[str] = set()
    for candidate in package.candidate_refs:
        if not candidate.candidate_id:
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.MISSING_CANDIDATE_ID,
                    "candidate_id is required.",
                    "candidate_refs.candidate_id",
                )
            )
        if candidate.candidate_id in seen:
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.DUPLICATE_CANDIDATE_ID,
                    "Candidate ids must be unique.",
                    "candidate_refs",
                )
            )
        seen.add(candidate.candidate_id)
        if candidate.candidate_kind is None:
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.MISSING_CANDIDATE_KIND,
                    "candidate_kind is required.",
                    f"candidate_refs.{candidate.candidate_id}.candidate_kind",
                )
            )
        if not _candidate_has_evidence_ref(candidate):
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.MISSING_CANDIDATE_EVIDENCE_REF,
                    "Candidate must reference an artifact, timeline event, consequence, or replay frame.",
                    f"candidate_refs.{candidate.candidate_id}",
                )
            )
        if not candidate.not_authoritative:
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.CANDIDATE_NOT_AUTHORITATIVE_REQUIRED,
                    "Candidate refs must remain not_authoritative=True.",
                    f"candidate_refs.{candidate.candidate_id}.not_authoritative",
                )
            )
        if candidate.canonical_state_mutated:
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.CANDIDATE_CANONICAL_MUTATION_REJECTED,
                    "Candidate refs cannot mutate canonical state.",
                    f"candidate_refs.{candidate.candidate_id}.canonical_state_mutated",
                )
            )
        if not candidate.evidence_only:
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.CANDIDATE_EVIDENCE_ONLY_REQUIRED,
                    "Candidate refs must remain evidence only.",
                    f"candidate_refs.{candidate.candidate_id}.evidence_only",
                )
            )
        if candidate.affects_behavior_memory:
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED,
                    "Rejected or ignored sandbox outputs cannot affect behavior memory.",
                    f"candidate_refs.{candidate.candidate_id}.affects_behavior_memory",
                )
            )


def _validate_package_boundary_flags(
    package: AiSandboxReviewHandoffPackage,
    errors: list[AiSandboxReviewHandoffValidationViolation],
) -> None:
    checks = (
        (
            not package.requires_human_review,
            AiSandboxReviewHandoffViolationCode.HUMAN_REVIEW_REQUIRED,
            "Handoff packages must require human review.",
            "requires_human_review",
        ),
        (
            not package.not_authoritative,
            AiSandboxReviewHandoffViolationCode.PACKAGE_NOT_AUTHORITATIVE_REQUIRED,
            "Handoff package must remain not_authoritative=True.",
            "not_authoritative",
        ),
        (
            package.canonical_state_mutated,
            AiSandboxReviewHandoffViolationCode.CANONICAL_MUTATION_REJECTED,
            "Handoff package cannot mutate canonical state.",
            "canonical_state_mutated",
        ),
        (
            package.creates_draft_action,
            AiSandboxReviewHandoffViolationCode.DRAFT_ACTION_CREATION_REJECTED,
            "Handoff package cannot create DraftAction.",
            "creates_draft_action",
        ),
        (
            package.creates_reviewed_action,
            AiSandboxReviewHandoffViolationCode.REVIEWED_ACTION_CREATION_REJECTED,
            "Handoff package cannot create ReviewedAction.",
            "creates_reviewed_action",
        ),
        (
            package.creates_authoritative_action,
            AiSandboxReviewHandoffViolationCode.AUTHORITATIVE_ACTION_CREATION_REJECTED,
            "Handoff package cannot create authoritative action.",
            "creates_authoritative_action",
        ),
        (
            package.review_enqueued,
            AiSandboxReviewHandoffViolationCode.REVIEW_ENQUEUE_REJECTED,
            "Handoff package cannot enqueue review.",
            "review_enqueued",
        ),
        (
            package.db_written,
            AiSandboxReviewHandoffViolationCode.DB_WRITE_REJECTED,
            "Handoff package cannot represent DB writes.",
            "db_written",
        ),
        (
            package.table_loop_used,
            AiSandboxReviewHandoffViolationCode.TABLE_LOOP_REJECTED,
            "Handoff package cannot represent table-loop usage.",
            "table_loop_used",
        ),
        (
            package.auto_approved,
            AiSandboxReviewHandoffViolationCode.AUTO_APPROVE_REJECTED,
            "Handoff package cannot represent auto approval.",
            "auto_approved",
        ),
        (
            package.ignored_outputs_affect_behavior_memory,
            AiSandboxReviewHandoffViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED,
            "Ignored sandbox outputs cannot affect behavior memory.",
            "ignored_outputs_affect_behavior_memory",
        ),
    )
    for failed, code, message, field in checks:
        if failed:
            errors.append(_error(code, message, field))


def _candidate_has_evidence_ref(candidate: AiSandboxReviewHandoffCandidateRef) -> bool:
    return any(
        (
            candidate.artifact_id,
            candidate.timeline_event_id,
            candidate.consequence_id,
            candidate.replay_frame_id,
        )
    )


def _package_marker_fields(
    package: AiSandboxReviewHandoffPackage,
) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("package_id", package.package_id),
        ("run_id", package.run_id),
        ("source_manifest_id", package.source_manifest_id),
        ("source_history_entry_id", package.source_history_entry_id or ""),
        ("replay_package_id", package.replay_package_id or ""),
        ("export_package_id", package.export_package_id or ""),
        *_metadata_fields("metadata", package.metadata or {}),
    ]
    for candidate in package.candidate_refs:
        fields.extend(
            (
                ("candidate.candidate_id", candidate.candidate_id),
                ("candidate.artifact_id", candidate.artifact_id or ""),
                ("candidate.timeline_event_id", candidate.timeline_event_id or ""),
                ("candidate.consequence_id", candidate.consequence_id or ""),
                ("candidate.replay_frame_id", candidate.replay_frame_id or ""),
                *_metadata_fields("candidate.metadata", candidate.metadata or {}),
            )
        )
    return tuple(fields)


def _validate_marker_fields(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxReviewHandoffValidationViolation],
) -> None:
    for field, value in fields:
        lowered = value.casefold()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.RAW_MARKER_REJECTED,
                    "Raw context/provider/model/session markers are forbidden.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.SECRET_MARKER_REJECTED,
                    "Private or secret markers are forbidden.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Authoritative markers are forbidden.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
                    "Review enqueue, approve, or table-loop markers are forbidden.",
                    field,
                )
            )
        if _contains_production_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReviewHandoffViolationCode.PRODUCTION_MARKER_REJECTED,
                    "Production/autonomous wording markers are forbidden.",
                    field,
                )
            )


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> list[tuple[str, str]]:
    return [(f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items()]


def _validation_result(
    errors: Sequence[AiSandboxReviewHandoffValidationViolation],
    *,
    sanitized_metadata: Mapping[str, str],
) -> AiSandboxReviewHandoffValidationResult:
    return AiSandboxReviewHandoffValidationResult(
        is_valid=not errors,
        violations=tuple(errors),
        sanitized_metadata=sanitized_metadata,
    )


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
    )


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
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
            "authoritative_action",
            "authoritative action",
        )
    )


def _contains_review_or_table_loop_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "enqueue_review",
            "approve_action",
            "table_loop",
            "reviewed_action",
            "draft_action",
        )
    )


def _contains_production_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "production_ai_enabled",
            "production ai enabled",
            "autonomous_canonical",
            "autonomous canonical",
            "canonical_progression",
            "canonical progression",
        )
    )


def _coerce_candidate_kind(
    value: AiSandboxReviewHandoffCandidateKind | str | None,
) -> AiSandboxReviewHandoffCandidateKind | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxReviewHandoffCandidateKind)
        else AiSandboxReviewHandoffCandidateKind(str(value))
    )


def _coerce_package_kind(
    value: AiSandboxReviewHandoffPackageKind | str | None,
) -> AiSandboxReviewHandoffPackageKind | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxReviewHandoffPackageKind)
        else AiSandboxReviewHandoffPackageKind(str(value))
    )


def _normalize_required_text(value: Any, max_length: int = _MAX_LABEL_LENGTH) -> str:
    return str(value or "").strip()[:max_length]


def _normalize_optional_text(value: Any, max_length: int = _MAX_LABEL_LENGTH) -> str | None:
    normalized = str(value).strip()[:max_length] if value is not None else ""
    return normalized or None


def _normalize_metadata(metadata: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for key, value in list(metadata.items())[:_MAX_METADATA_ITEMS]:
        normalized_key = str(key).strip()[:_MAX_LABEL_LENGTH]
        if not normalized_key:
            continue
        normalized[normalized_key] = str(value).strip()[:_MAX_METADATA_VALUE_LENGTH]
    return normalized


def _error(
    code: AiSandboxReviewHandoffViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxReviewHandoffValidationViolation:
    return AiSandboxReviewHandoffValidationViolation(
        code=code,
        message=message,
        field=field,
    )
