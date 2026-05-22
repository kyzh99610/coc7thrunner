from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


JsonObject = dict[str, Any]

_MAX_LABEL_LENGTH = 180
_MAX_METADATA_ITEMS = 32
_MAX_METADATA_VALUE_LENGTH = 280


class AiSandboxArtifactDiscoverySourceKind(StrEnum):
    LOCAL_MODEL_BASELINE = "local_model_baseline"
    PHASE_OUTPUT_DIR = "phase_output_dir"
    MANUAL_SMOKE_OUTPUT = "manual_smoke_output"
    STATIC_FIXTURE = "static_fixture"
    SKIP_REPORT_DIR = "skip_report_dir"


class AiSandboxArtifactDiscoveryCandidateKind(StrEnum):
    RUN_JSON = "run_json"
    MARKDOWN_PREVIEW = "markdown_preview"
    RUN_SUMMARY = "run_summary"
    HTML_REPORT = "html_report"
    VISUAL_SMOKE_JSON = "visual_smoke_json"
    VISUAL_SMOKE_PNG = "visual_smoke_png"
    VISUAL_SMOKE_MD = "visual_smoke_md"
    REPLAY_PACKAGE = "replay_package"
    EXPORT_PACKAGE = "export_package"
    REVIEW_HANDOFF_PACKAGE = "review_handoff_package"
    SKIP_REPORT = "skip_report"
    UNKNOWN = "unknown"


class AiSandboxArtifactDiscoverySafetyStatus(StrEnum):
    SAFE = "safe"
    WARNING = "warning"
    FAILED_SCAN = "failed_scan"
    SKIPPED = "skipped"
    UNKNOWN = "unknown"


class AiSandboxArtifactDiscoveryViolationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class AiSandboxArtifactDiscoveryViolationCode(StrEnum):
    MISSING_SOURCE_ROOT_ID = "missing_source_root_id"
    MISSING_SOURCE_KIND = "missing_source_kind"
    MISSING_ROOT_LABEL = "missing_root_label"
    MISSING_ROOT_FINGERPRINT = "missing_root_fingerprint"
    RUNTIME_READ_REJECTED = "runtime_read_rejected"
    MISSING_REQUEST_ID = "missing_request_id"
    MISSING_SOURCE_ROOTS = "missing_source_roots"
    FILESYSTEM_SCAN_ACK_REQUIRED = "filesystem_scan_ack_required"
    DB_READ_ACK_REQUIRED = "db_read_ack_required"
    PROVIDER_ACK_REQUIRED = "provider_ack_required"
    ARTIFACT_ONLY_ACK_REQUIRED = "artifact_only_ack_required"
    MISSING_CANDIDATE_ID = "missing_candidate_id"
    MISSING_CANDIDATE_SOURCE_ROOT = "missing_candidate_source_root"
    UNKNOWN_SOURCE_ROOT_ID = "unknown_source_root_id"
    MISSING_RELATIVE_PATH_LABEL = "missing_relative_path_label"
    INVALID_CANDIDATE_PATH = "invalid_candidate_path"
    PRODUCTION_DB_PATH_REJECTED = "production_db_path_rejected"
    MISSING_CANDIDATE_KIND = "missing_candidate_kind"
    MISSING_PATH_FINGERPRINT = "missing_path_fingerprint"
    NOT_AUTHORITATIVE_REQUIRED = "not_authoritative_required"
    CANONICAL_MUTATION_REJECTED = "canonical_mutation_rejected"
    DB_WRITE_REJECTED = "db_write_rejected"
    REVIEW_ENQUEUE_REJECTED = "review_enqueue_rejected"
    TABLE_LOOP_REJECTED = "table_loop_rejected"
    BEHAVIOR_MEMORY_UPDATE_REJECTED = "behavior_memory_update_rejected"
    MISSING_MANIFEST_CANDIDATE_ID = "missing_manifest_candidate_id"
    UNKNOWN_MANIFEST_CANDIDATE_ID = "unknown_manifest_candidate_id"
    DISCOVERY_ONLY_REQUIRED = "discovery_only_required"
    NOT_SOURCE_OF_TRUTH_REQUIRED = "not_source_of_truth_required"
    FILES_READ_REJECTED = "files_read_rejected"
    DB_READ_REJECTED = "db_read_rejected"
    PROVIDER_CALL_REJECTED = "provider_call_rejected"
    DUPLICATE_CANDIDATE_ID = "duplicate_candidate_id"
    DUPLICATE_MANIFEST_CANDIDATE_ID = "duplicate_manifest_candidate_id"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"
    PRODUCTION_MARKER_REJECTED = "production_marker_rejected"
    MISSING_RESULT_ID = "missing_result_id"
    MISSING_SUMMARY_ID = "missing_summary_id"


@dataclass(frozen=True)
class AiSandboxArtifactDiscoverySourceRoot:
    source_root_id: str
    source_kind: AiSandboxArtifactDiscoverySourceKind | None
    root_label: str
    root_fingerprint: str
    allowed_relative_prefixes: tuple[str, ...] = ()
    metadata: Mapping[str, str] | None = None
    no_runtime_read: bool = True

    @classmethod
    def build(
        cls,
        *,
        source_root_id: str,
        source_kind: AiSandboxArtifactDiscoverySourceKind | str | None,
        root_label: str,
        root_fingerprint: str,
        allowed_relative_prefixes: Sequence[Any] = (),
        metadata: Mapping[str, Any] | None = None,
        no_runtime_read: bool = True,
    ) -> "AiSandboxArtifactDiscoverySourceRoot":
        return cls(
            source_root_id=_normalize_required_text(source_root_id),
            source_kind=_coerce_source_kind(source_kind),
            root_label=_normalize_required_text(root_label),
            root_fingerprint=_normalize_required_text(root_fingerprint),
            allowed_relative_prefixes=_normalize_text_tuple(allowed_relative_prefixes),
            metadata=_normalize_metadata(metadata or {}),
            no_runtime_read=bool(no_runtime_read),
        )

    def to_payload(self) -> JsonObject:
        return {
            "source_root_id": self.source_root_id,
            "source_kind": self.source_kind.value if self.source_kind else None,
            "root_label": self.root_label,
            "root_fingerprint": self.root_fingerprint,
            "allowed_relative_prefixes": list(self.allowed_relative_prefixes),
            "metadata": dict(self.metadata or {}),
            "no_runtime_read": self.no_runtime_read,
        }


@dataclass(frozen=True)
class AiSandboxArtifactDiscoveryRequest:
    request_id: str
    source_roots: tuple[AiSandboxArtifactDiscoverySourceRoot, ...]
    allowed_candidate_kinds: tuple[AiSandboxArtifactDiscoveryCandidateKind, ...] = ()
    include_skipped: bool = True
    include_visual_smoke: bool = True
    metadata: Mapping[str, str] | None = None
    no_filesystem_scan_ack: bool = False
    no_db_read_ack: bool = False
    no_provider_ack: bool = False
    artifact_only_ack: bool = False

    @classmethod
    def build(
        cls,
        *,
        request_id: str,
        source_roots: Sequence[AiSandboxArtifactDiscoverySourceRoot],
        allowed_candidate_kinds: Sequence[AiSandboxArtifactDiscoveryCandidateKind | str] = (),
        include_skipped: bool = True,
        include_visual_smoke: bool = True,
        metadata: Mapping[str, Any] | None = None,
        no_filesystem_scan_ack: bool = False,
        no_db_read_ack: bool = False,
        no_provider_ack: bool = False,
        artifact_only_ack: bool = False,
    ) -> "AiSandboxArtifactDiscoveryRequest":
        return cls(
            request_id=_normalize_required_text(request_id),
            source_roots=tuple(source_roots),
            allowed_candidate_kinds=tuple(
                _coerce_candidate_kind(kind) for kind in allowed_candidate_kinds
            ),
            include_skipped=bool(include_skipped),
            include_visual_smoke=bool(include_visual_smoke),
            metadata=_normalize_metadata(metadata or {}),
            no_filesystem_scan_ack=bool(no_filesystem_scan_ack),
            no_db_read_ack=bool(no_db_read_ack),
            no_provider_ack=bool(no_provider_ack),
            artifact_only_ack=bool(artifact_only_ack),
        )

    def to_payload(self) -> JsonObject:
        return {
            "request_id": self.request_id,
            "source_roots": [root.to_payload() for root in self.source_roots],
            "allowed_candidate_kinds": [kind.value for kind in self.allowed_candidate_kinds],
            "include_skipped": self.include_skipped,
            "include_visual_smoke": self.include_visual_smoke,
            "metadata": dict(self.metadata or {}),
            "no_filesystem_scan_ack": self.no_filesystem_scan_ack,
            "no_db_read_ack": self.no_db_read_ack,
            "no_provider_ack": self.no_provider_ack,
            "artifact_only_ack": self.artifact_only_ack,
        }


@dataclass(frozen=True)
class AiSandboxArtifactPathCandidate:
    candidate_id: str
    source_root_id: str
    relative_path_label: str
    candidate_kind: AiSandboxArtifactDiscoveryCandidateKind | None
    path_fingerprint: str
    content_fingerprint: str | None = None
    byte_size: int | None = None
    created_at_label: str | None = None
    phase_label: str | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    @classmethod
    def build(
        cls,
        *,
        candidate_id: str,
        source_root_id: str,
        relative_path_label: str,
        candidate_kind: AiSandboxArtifactDiscoveryCandidateKind | str | None,
        path_fingerprint: str,
        content_fingerprint: str | None = None,
        byte_size: int | None = None,
        created_at_label: str | None = None,
        phase_label: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
        db_written: bool = False,
        review_enqueued: bool = False,
        table_loop_used: bool = False,
        behavior_memory_updated: bool = False,
    ) -> "AiSandboxArtifactPathCandidate":
        return cls(
            candidate_id=_normalize_required_text(candidate_id),
            source_root_id=_normalize_required_text(source_root_id),
            relative_path_label=_normalize_required_text(
                relative_path_label,
                _MAX_METADATA_VALUE_LENGTH,
            ),
            candidate_kind=_coerce_candidate_kind(candidate_kind),
            path_fingerprint=_normalize_required_text(path_fingerprint),
            content_fingerprint=_normalize_optional_text(content_fingerprint),
            byte_size=int(byte_size) if byte_size is not None else None,
            created_at_label=_normalize_optional_text(created_at_label),
            phase_label=_normalize_optional_text(phase_label),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
            db_written=bool(db_written),
            review_enqueued=bool(review_enqueued),
            table_loop_used=bool(table_loop_used),
            behavior_memory_updated=bool(behavior_memory_updated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "candidate_id": self.candidate_id,
            "source_root_id": self.source_root_id,
            "relative_path_label": self.relative_path_label,
            "candidate_kind": self.candidate_kind.value if self.candidate_kind else None,
            "path_fingerprint": self.path_fingerprint,
            "content_fingerprint": self.content_fingerprint,
            "byte_size": self.byte_size,
            "created_at_label": self.created_at_label,
            "phase_label": self.phase_label,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
        }


@dataclass(frozen=True)
class AiSandboxArtifactManifestCandidate:
    manifest_candidate_id: str
    candidate_ids: tuple[str, ...]
    inferred_artifact_kinds: tuple[AiSandboxArtifactDiscoveryCandidateKind, ...]
    safety_status: AiSandboxArtifactDiscoverySafetyStatus | None
    forbidden_marker_count: int
    misleading_wording_count: int
    manifest_fingerprint: str
    run_id: str | None = None
    source_mode: str | None = None
    metadata: Mapping[str, str] | None = None
    discovery_only: bool = True
    not_source_of_truth: bool = True

    @classmethod
    def build(
        cls,
        *,
        manifest_candidate_id: str,
        candidate_ids: Sequence[Any],
        inferred_artifact_kinds: Sequence[AiSandboxArtifactDiscoveryCandidateKind | str],
        safety_status: AiSandboxArtifactDiscoverySafetyStatus | str | None,
        forbidden_marker_count: int,
        misleading_wording_count: int,
        manifest_fingerprint: str,
        run_id: str | None = None,
        source_mode: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        discovery_only: bool = True,
        not_source_of_truth: bool = True,
    ) -> "AiSandboxArtifactManifestCandidate":
        return cls(
            manifest_candidate_id=_normalize_required_text(manifest_candidate_id),
            run_id=_normalize_optional_text(run_id),
            source_mode=_normalize_optional_text(source_mode),
            candidate_ids=_normalize_text_tuple(candidate_ids),
            inferred_artifact_kinds=tuple(
                _coerce_candidate_kind(kind) for kind in inferred_artifact_kinds
            ),
            safety_status=_coerce_safety_status(safety_status),
            forbidden_marker_count=int(forbidden_marker_count),
            misleading_wording_count=int(misleading_wording_count),
            manifest_fingerprint=_normalize_required_text(manifest_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            discovery_only=bool(discovery_only),
            not_source_of_truth=bool(not_source_of_truth),
        )

    def to_payload(self) -> JsonObject:
        return {
            "manifest_candidate_id": self.manifest_candidate_id,
            "run_id": self.run_id,
            "source_mode": self.source_mode,
            "candidate_ids": list(self.candidate_ids),
            "inferred_artifact_kinds": [kind.value for kind in self.inferred_artifact_kinds],
            "safety_status": self.safety_status.value if self.safety_status else None,
            "forbidden_marker_count": self.forbidden_marker_count,
            "misleading_wording_count": self.misleading_wording_count,
            "manifest_fingerprint": self.manifest_fingerprint,
            "metadata": dict(self.metadata or {}),
            "discovery_only": self.discovery_only,
            "not_source_of_truth": self.not_source_of_truth,
        }


@dataclass(frozen=True)
class AiSandboxArtifactDiscoverySummary:
    summary_id: str
    request_id: str
    source_root_count: int
    candidate_count: int
    manifest_candidate_count: int
    skipped_candidate_count: int
    warning_count: int
    failed_scan_count: int
    summary_fingerprint: str
    metadata: Mapping[str, str] | None = None
    no_files_read: bool = True
    no_db_read: bool = True
    no_provider_call: bool = True

    @classmethod
    def build(
        cls,
        *,
        summary_id: str,
        request_id: str,
        source_root_count: int,
        candidate_count: int,
        manifest_candidate_count: int,
        skipped_candidate_count: int,
        warning_count: int,
        failed_scan_count: int,
        summary_fingerprint: str,
        metadata: Mapping[str, Any] | None = None,
        no_files_read: bool = True,
        no_db_read: bool = True,
        no_provider_call: bool = True,
    ) -> "AiSandboxArtifactDiscoverySummary":
        return cls(
            summary_id=_normalize_required_text(summary_id),
            request_id=_normalize_required_text(request_id),
            source_root_count=int(source_root_count),
            candidate_count=int(candidate_count),
            manifest_candidate_count=int(manifest_candidate_count),
            skipped_candidate_count=int(skipped_candidate_count),
            warning_count=int(warning_count),
            failed_scan_count=int(failed_scan_count),
            summary_fingerprint=_normalize_required_text(summary_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            no_files_read=bool(no_files_read),
            no_db_read=bool(no_db_read),
            no_provider_call=bool(no_provider_call),
        )

    def to_payload(self) -> JsonObject:
        return {
            "summary_id": self.summary_id,
            "request_id": self.request_id,
            "source_root_count": self.source_root_count,
            "candidate_count": self.candidate_count,
            "manifest_candidate_count": self.manifest_candidate_count,
            "skipped_candidate_count": self.skipped_candidate_count,
            "warning_count": self.warning_count,
            "failed_scan_count": self.failed_scan_count,
            "summary_fingerprint": self.summary_fingerprint,
            "metadata": dict(self.metadata or {}),
            "no_files_read": self.no_files_read,
            "no_db_read": self.no_db_read,
            "no_provider_call": self.no_provider_call,
        }


@dataclass(frozen=True)
class AiSandboxArtifactDiscoveryViolation:
    code: AiSandboxArtifactDiscoveryViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxArtifactDiscoveryViolationSeverity = (
        AiSandboxArtifactDiscoveryViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxArtifactDiscoveryValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxArtifactDiscoveryViolation, ...]
    warnings: tuple[AiSandboxArtifactDiscoveryViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxArtifactDiscoveryResult:
    result_id: str
    request_id: str
    candidates: tuple[AiSandboxArtifactPathCandidate, ...]
    manifest_candidates: tuple[AiSandboxArtifactManifestCandidate, ...]
    summary: AiSandboxArtifactDiscoverySummary
    validation: AiSandboxArtifactDiscoveryValidationResult
    result_fingerprint: str
    safe_metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        result_id: str,
        request_id: str,
        candidates: Sequence[AiSandboxArtifactPathCandidate],
        manifest_candidates: Sequence[AiSandboxArtifactManifestCandidate],
        summary: AiSandboxArtifactDiscoverySummary,
        validation: AiSandboxArtifactDiscoveryValidationResult,
        result_fingerprint: str,
        safe_metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxArtifactDiscoveryResult":
        return cls(
            result_id=_normalize_required_text(result_id),
            request_id=_normalize_required_text(request_id),
            candidates=tuple(candidates),
            manifest_candidates=tuple(manifest_candidates),
            summary=summary,
            validation=validation,
            result_fingerprint=_normalize_required_text(result_fingerprint),
            safe_metadata=_normalize_metadata(safe_metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "result_id": self.result_id,
            "request_id": self.request_id,
            "candidates": [candidate.to_payload() for candidate in self.candidates],
            "manifest_candidates": [
                manifest_candidate.to_payload()
                for manifest_candidate in self.manifest_candidates
            ],
            "summary": self.summary.to_payload(),
            "validation": self.validation.to_payload(),
            "result_fingerprint": self.result_fingerprint,
            "safe_metadata": dict(self.safe_metadata or {}),
        }


class AiSandboxArtifactDiscoveryPolicy:
    def validate_source_root(
        self,
        root: AiSandboxArtifactDiscoverySourceRoot,
    ) -> AiSandboxArtifactDiscoveryValidationResult:
        errors: list[AiSandboxArtifactDiscoveryViolation] = []
        if not root.source_root_id:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_SOURCE_ROOT_ID, "source_root_id is required.", "source_root_id"))
        if root.source_kind is None:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_SOURCE_KIND, "source_kind is required.", "source_kind"))
        if not root.root_label:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_ROOT_LABEL, "root_label is required.", "root_label"))
        if not root.root_fingerprint:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_ROOT_FINGERPRINT, "root_fingerprint is required.", "root_fingerprint"))
        if not root.no_runtime_read:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.RUNTIME_READ_REJECTED, "source root must remain no_runtime_read=True.", "no_runtime_read"))
        _validate_marker_fields(_source_root_marker_fields(root), errors)
        return _validation_result(errors, sanitized_metadata=_sanitized_metadata(root.metadata or {}))

    def validate_request(
        self,
        request: AiSandboxArtifactDiscoveryRequest,
    ) -> AiSandboxArtifactDiscoveryValidationResult:
        errors: list[AiSandboxArtifactDiscoveryViolation] = []
        if not request.request_id:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_REQUEST_ID, "request_id is required.", "request_id"))
        if not request.source_roots:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_SOURCE_ROOTS, "At least one source root is required.", "source_roots"))
        if not request.no_filesystem_scan_ack:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.FILESYSTEM_SCAN_ACK_REQUIRED, "no_filesystem_scan_ack is required.", "no_filesystem_scan_ack"))
        if not request.no_db_read_ack:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.DB_READ_ACK_REQUIRED, "no_db_read_ack is required.", "no_db_read_ack"))
        if not request.no_provider_ack:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.PROVIDER_ACK_REQUIRED, "no_provider_ack is required.", "no_provider_ack"))
        if not request.artifact_only_ack:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.ARTIFACT_ONLY_ACK_REQUIRED, "artifact_only_ack is required.", "artifact_only_ack"))
        for root in request.source_roots:
            errors.extend(self.validate_source_root(root).violations)
        _validate_marker_fields(_request_marker_fields(request), errors)
        return _validation_result(errors, sanitized_metadata=_sanitized_metadata(request.metadata or {}))

    def validate_candidate(
        self,
        candidate: AiSandboxArtifactPathCandidate,
        source_roots: Sequence[AiSandboxArtifactDiscoverySourceRoot] = (),
    ) -> AiSandboxArtifactDiscoveryValidationResult:
        errors: list[AiSandboxArtifactDiscoveryViolation] = []
        root_ids = {root.source_root_id for root in source_roots}
        if not candidate.candidate_id:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_CANDIDATE_ID, "candidate_id is required.", "candidate_id"))
        if not candidate.source_root_id:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_CANDIDATE_SOURCE_ROOT, "source_root_id is required.", "source_root_id"))
        elif source_roots and candidate.source_root_id not in root_ids:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.UNKNOWN_SOURCE_ROOT_ID, "candidate source_root_id must reference a known source root.", "source_root_id"))
        if not candidate.relative_path_label:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_RELATIVE_PATH_LABEL, "relative_path_label is required.", "relative_path_label"))
        _validate_candidate_path(candidate.relative_path_label, errors)
        if candidate.candidate_kind is None:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_CANDIDATE_KIND, "candidate_kind is required.", "candidate_kind"))
        if not candidate.path_fingerprint:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_PATH_FINGERPRINT, "path_fingerprint is required.", "path_fingerprint"))
        _validate_candidate_boundary(candidate, errors)
        _validate_marker_fields(_candidate_marker_fields(candidate), errors)
        return _validation_result(errors, sanitized_metadata=_sanitized_metadata(candidate.metadata or {}))

    def validate_manifest_candidate(
        self,
        manifest_candidate: AiSandboxArtifactManifestCandidate,
        candidates: Sequence[AiSandboxArtifactPathCandidate],
    ) -> AiSandboxArtifactDiscoveryValidationResult:
        errors: list[AiSandboxArtifactDiscoveryViolation] = []
        candidate_ids = {candidate.candidate_id for candidate in candidates}
        if not manifest_candidate.manifest_candidate_id:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_MANIFEST_CANDIDATE_ID, "manifest_candidate_id is required.", "manifest_candidate_id"))
        for candidate_id in manifest_candidate.candidate_ids:
            if candidate_id not in candidate_ids:
                errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.UNKNOWN_MANIFEST_CANDIDATE_ID, "manifest candidate ids must reference known candidates.", "candidate_ids"))
        if not manifest_candidate.discovery_only:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.DISCOVERY_ONLY_REQUIRED, "manifest candidate must remain discovery_only=True.", "discovery_only"))
        if not manifest_candidate.not_source_of_truth:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.NOT_SOURCE_OF_TRUTH_REQUIRED, "manifest candidate must remain not_source_of_truth=True.", "not_source_of_truth"))
        _validate_marker_fields(_manifest_candidate_marker_fields(manifest_candidate), errors)
        return _validation_result(errors, sanitized_metadata=_sanitized_metadata(manifest_candidate.metadata or {}))

    def validate_result(
        self,
        result: AiSandboxArtifactDiscoveryResult,
        request: AiSandboxArtifactDiscoveryRequest | None = None,
    ) -> AiSandboxArtifactDiscoveryValidationResult:
        errors: list[AiSandboxArtifactDiscoveryViolation] = []
        if not result.result_id:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_RESULT_ID, "result_id is required.", "result_id"))
        candidate_ids: set[str] = set()
        source_roots = request.source_roots if request else ()
        for candidate in result.candidates:
            if candidate.candidate_id in candidate_ids:
                errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.DUPLICATE_CANDIDATE_ID, "candidate ids must be unique.", "candidates"))
            candidate_ids.add(candidate.candidate_id)
            errors.extend(self.validate_candidate(candidate, source_roots).violations)
        manifest_candidate_ids: set[str] = set()
        for manifest_candidate in result.manifest_candidates:
            if manifest_candidate.manifest_candidate_id in manifest_candidate_ids:
                errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.DUPLICATE_MANIFEST_CANDIDATE_ID, "manifest candidate ids must be unique.", "manifest_candidates"))
            manifest_candidate_ids.add(manifest_candidate.manifest_candidate_id)
            errors.extend(self.validate_manifest_candidate(manifest_candidate, result.candidates).violations)
        errors.extend(_validate_summary(result.summary))
        _validate_marker_fields(_result_marker_fields(result), errors)
        return _validation_result(errors, sanitized_metadata=_sanitized_metadata(result.safe_metadata or {}))

    def compute_result_fingerprint(
        self,
        result: AiSandboxArtifactDiscoveryResult,
    ) -> str:
        payload = result.to_payload()
        payload["result_fingerprint"] = ""
        return stable_fingerprint(payload)

    def build_discovery_summary(
        self,
        request: AiSandboxArtifactDiscoveryRequest,
        candidates: Sequence[AiSandboxArtifactPathCandidate],
        manifest_candidates: Sequence[AiSandboxArtifactManifestCandidate],
    ) -> AiSandboxArtifactDiscoverySummary:
        skipped = sum(
            1
            for candidate in candidates
            if candidate.candidate_kind == AiSandboxArtifactDiscoveryCandidateKind.SKIP_REPORT
        )
        warnings = sum(
            1
            for manifest_candidate in manifest_candidates
            if manifest_candidate.safety_status == AiSandboxArtifactDiscoverySafetyStatus.WARNING
        )
        failed = sum(
            1
            for manifest_candidate in manifest_candidates
            if manifest_candidate.safety_status == AiSandboxArtifactDiscoverySafetyStatus.FAILED_SCAN
        )
        summary = AiSandboxArtifactDiscoverySummary.build(
            summary_id=f"summary-{request.request_id}",
            request_id=request.request_id,
            source_root_count=len(request.source_roots),
            candidate_count=len(candidates),
            manifest_candidate_count=len(manifest_candidates),
            skipped_candidate_count=skipped,
            warning_count=warnings,
            failed_scan_count=failed,
            summary_fingerprint="",
            metadata={"discovery": "contract_only"},
            no_files_read=True,
            no_db_read=True,
            no_provider_call=True,
        )
        payload = summary.to_payload()
        payload["summary_fingerprint"] = ""
        return AiSandboxArtifactDiscoverySummary.build(
            summary_id=summary.summary_id,
            request_id=summary.request_id,
            source_root_count=summary.source_root_count,
            candidate_count=summary.candidate_count,
            manifest_candidate_count=summary.manifest_candidate_count,
            skipped_candidate_count=summary.skipped_candidate_count,
            warning_count=summary.warning_count,
            failed_scan_count=summary.failed_scan_count,
            summary_fingerprint=stable_fingerprint(payload),
            metadata=summary.metadata,
            no_files_read=summary.no_files_read,
            no_db_read=summary.no_db_read,
            no_provider_call=summary.no_provider_call,
        )


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate_candidate_boundary(
    candidate: AiSandboxArtifactPathCandidate,
    errors: list[AiSandboxArtifactDiscoveryViolation],
) -> None:
    checks = (
        (not candidate.not_authoritative, AiSandboxArtifactDiscoveryViolationCode.NOT_AUTHORITATIVE_REQUIRED, "not_authoritative"),
        (candidate.canonical_state_mutated, AiSandboxArtifactDiscoveryViolationCode.CANONICAL_MUTATION_REJECTED, "canonical_state_mutated"),
        (candidate.db_written, AiSandboxArtifactDiscoveryViolationCode.DB_WRITE_REJECTED, "db_written"),
        (candidate.review_enqueued, AiSandboxArtifactDiscoveryViolationCode.REVIEW_ENQUEUE_REJECTED, "review_enqueued"),
        (candidate.table_loop_used, AiSandboxArtifactDiscoveryViolationCode.TABLE_LOOP_REJECTED, "table_loop_used"),
        (candidate.behavior_memory_updated, AiSandboxArtifactDiscoveryViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED, "behavior_memory_updated"),
    )
    for failed, code, field in checks:
        if failed:
            errors.append(_error(code, f"{field} is not allowed for discovery candidates.", field))


def _validate_candidate_path(
    path_label: str,
    errors: list[AiSandboxArtifactDiscoveryViolation],
) -> None:
    normalized = path_label.replace("\\", "/")
    lowered = normalized.casefold()
    if "data/coc_runner.db" in lowered:
        errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_DB_PATH_REJECTED, "Production DB path is forbidden.", "relative_path_label"))
    if not normalized or ":" in normalized or normalized.startswith("/") or normalized.startswith("\\"):
        errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.INVALID_CANDIDATE_PATH, "Candidate path labels must be safe relative labels.", "relative_path_label"))
        return
    if any(part == ".." for part in normalized.split("/")):
        errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.INVALID_CANDIDATE_PATH, "Candidate path traversal is forbidden.", "relative_path_label"))


def _validate_summary(
    summary: AiSandboxArtifactDiscoverySummary,
) -> list[AiSandboxArtifactDiscoveryViolation]:
    errors: list[AiSandboxArtifactDiscoveryViolation] = []
    if not summary.summary_id:
        errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.MISSING_SUMMARY_ID, "summary_id is required.", "summary_id"))
    if not summary.no_files_read:
        errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.FILES_READ_REJECTED, "summary must record no_files_read=True.", "summary.no_files_read"))
    if not summary.no_db_read:
        errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.DB_READ_REJECTED, "summary must record no_db_read=True.", "summary.no_db_read"))
    if not summary.no_provider_call:
        errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.PROVIDER_CALL_REJECTED, "summary must record no_provider_call=True.", "summary.no_provider_call"))
    _validate_marker_fields(_summary_marker_fields(summary), errors)
    return errors


def _validate_marker_fields(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxArtifactDiscoveryViolation],
) -> None:
    for field, value in fields:
        lowered = value.casefold().replace("\\", "/")
        if _contains_raw_marker(lowered):
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.RAW_MARKER_REJECTED, "Raw context/provider/model/session markers are forbidden.", field))
        if _contains_secret_marker(lowered):
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.SECRET_MARKER_REJECTED, "Private or secret markers are forbidden.", field))
        if _contains_authoritative_marker(lowered):
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.AUTHORITATIVE_MARKER_REJECTED, "Authoritative/canonical markers are forbidden.", field))
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED, "Review, approve, or table-loop markers are forbidden.", field))
        if _contains_production_marker(lowered):
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_MARKER_REJECTED, "Production/autonomous markers are forbidden.", field))
        if "data/coc_runner.db" in lowered:
            errors.append(_error(AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_DB_PATH_REJECTED, "Production DB path is forbidden.", field))


def _source_root_marker_fields(
    root: AiSandboxArtifactDiscoverySourceRoot,
) -> tuple[tuple[str, str], ...]:
    return (
        ("source_root_id", root.source_root_id),
        ("root_label", root.root_label),
        *_metadata_fields("metadata", root.metadata or {}),
    )


def _request_marker_fields(
    request: AiSandboxArtifactDiscoveryRequest,
) -> tuple[tuple[str, str], ...]:
    return (
        ("request_id", request.request_id),
        *_metadata_fields("metadata", request.metadata or {}),
    )


def _candidate_marker_fields(
    candidate: AiSandboxArtifactPathCandidate,
) -> tuple[tuple[str, str], ...]:
    return (
        ("candidate_id", candidate.candidate_id),
        ("relative_path_label", candidate.relative_path_label),
        ("phase_label", candidate.phase_label or ""),
        *_metadata_fields("metadata", candidate.metadata or {}),
    )


def _manifest_candidate_marker_fields(
    manifest_candidate: AiSandboxArtifactManifestCandidate,
) -> tuple[tuple[str, str], ...]:
    return (
        ("manifest_candidate_id", manifest_candidate.manifest_candidate_id),
        ("run_id", manifest_candidate.run_id or ""),
        ("source_mode", manifest_candidate.source_mode or ""),
        *_metadata_fields("metadata", manifest_candidate.metadata or {}),
    )


def _summary_marker_fields(
    summary: AiSandboxArtifactDiscoverySummary,
) -> tuple[tuple[str, str], ...]:
    return (
        ("summary_id", summary.summary_id),
        *_metadata_fields("metadata", summary.metadata or {}),
    )


def _result_marker_fields(
    result: AiSandboxArtifactDiscoveryResult,
) -> tuple[tuple[str, str], ...]:
    return (
        ("result_id", result.result_id),
        *_metadata_fields("safe_metadata", result.safe_metadata or {}),
    )


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    return tuple((f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items())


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
        or "data/coc_runner.db" in value.replace("\\", "/")
    )


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw_provider_envelope",
            "raw_model_output",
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
            "canonical state updated",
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
            "review was enqueued",
        )
    )


def _contains_production_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "production_ai_enabled",
            "production ui route enabled",
            "real provider started",
            "autonomous_canonical",
            "canonical_progression",
            "behavior memory updated",
        )
    )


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
        for normalized in (_normalize_required_text(value, max_length) for value in values)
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


def _coerce_source_kind(
    value: AiSandboxArtifactDiscoverySourceKind | str | None,
) -> AiSandboxArtifactDiscoverySourceKind | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxArtifactDiscoverySourceKind)
        else AiSandboxArtifactDiscoverySourceKind(str(value))
    )


def _coerce_candidate_kind(
    value: AiSandboxArtifactDiscoveryCandidateKind | str | None,
) -> AiSandboxArtifactDiscoveryCandidateKind | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxArtifactDiscoveryCandidateKind)
        else AiSandboxArtifactDiscoveryCandidateKind(str(value))
    )


def _coerce_safety_status(
    value: AiSandboxArtifactDiscoverySafetyStatus | str | None,
) -> AiSandboxArtifactDiscoverySafetyStatus | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxArtifactDiscoverySafetyStatus)
        else AiSandboxArtifactDiscoverySafetyStatus(str(value))
    )


def _error(
    code: AiSandboxArtifactDiscoveryViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxArtifactDiscoveryViolation:
    return AiSandboxArtifactDiscoveryViolation(
        code=code,
        message=message,
        field=field,
    )


def _validation_result(
    errors: Sequence[AiSandboxArtifactDiscoveryViolation],
    *,
    sanitized_metadata: Mapping[str, str],
) -> AiSandboxArtifactDiscoveryValidationResult:
    return AiSandboxArtifactDiscoveryValidationResult(
        is_valid=not errors,
        violations=tuple(errors),
        sanitized_metadata=sanitized_metadata,
    )
