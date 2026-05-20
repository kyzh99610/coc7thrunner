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


class AiSandboxReplayExportKind(StrEnum):
    REPLAY_PACKAGE = "replay_package"
    EXPORT_PACKAGE = "export_package"
    OBSERVER_REPLAY = "observer_replay"
    HANDOFF_READY_EXPORT = "handoff_ready_export"
    SAFE_FAILURE_EXPORT = "safe_failure_export"


class AiSandboxReplayFrameKind(StrEnum):
    TIMELINE_EVENT = "timeline_event"
    OBSERVER_SUMMARY = "observer_summary"
    PAUSE_CHECKPOINT = "pause_checkpoint"
    STOP_REASON = "stop_reason"
    SAFETY_SCAN = "safety_scan"


class AiSandboxReplayExportValidationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class AiSandboxReplayExportViolationCode(StrEnum):
    MISSING_REPLAY_PACKAGE_ID = "missing_replay_package_id"
    MISSING_RUN_ID = "missing_run_id"
    MISSING_MANIFEST_ID = "missing_manifest_id"
    MISSING_HISTORY_ENTRY_ID = "missing_history_entry_id"
    MISSING_TIMELINE_INDEX_ID = "missing_timeline_index_id"
    CANONICAL_SESSION_SNAPSHOT_REJECTED = "canonical_session_snapshot_rejected"
    NOT_AUTHORITATIVE_REQUIRED = "not_authoritative_required"
    CANONICAL_MUTATION_REJECTED = "canonical_mutation_rejected"
    DUPLICATE_REPLAY_FRAME_ID = "duplicate_replay_frame_id"
    REPLAY_FRAME_RUN_ID_MISMATCH = "replay_frame_run_id_mismatch"
    REPLAY_FRAME_NOT_AUTHORITATIVE_REQUIRED = "replay_frame_not_authoritative_required"
    REPLAY_FRAME_CANONICAL_MUTATION_REJECTED = "replay_frame_canonical_mutation_rejected"
    DUPLICATE_TIMELINE_FRAME_ID = "duplicate_timeline_frame_id"
    CANONICAL_TIMELINE_REJECTED = "canonical_timeline_rejected"
    MISSING_EXPORT_PACKAGE_ID = "missing_export_package_id"
    MISSING_SOURCE_MANIFEST_ID = "missing_source_manifest_id"
    MISSING_SOURCE_HISTORY_ENTRY_ID = "missing_source_history_entry_id"
    MISSING_EXPORT_KIND = "missing_export_kind"
    DUPLICATE_EXPORT_ARTIFACT_ID = "duplicate_export_artifact_id"
    INVALID_EXPORT_ARTIFACT_PATH = "invalid_export_artifact_path"
    PRODUCTION_DB_PATH_REJECTED = "production_db_path_rejected"
    DRAFT_ACTION_CREATION_REJECTED = "draft_action_creation_rejected"
    REVIEWED_ACTION_CREATION_REJECTED = "reviewed_action_creation_rejected"
    AUTHORITATIVE_ACTION_CREATION_REJECTED = "authoritative_action_creation_rejected"
    DB_WRITE_REJECTED = "db_write_rejected"
    TABLE_LOOP_REJECTED = "table_loop_rejected"
    AUTO_APPROVE_REJECTED = "auto_approve_rejected"
    REVIEW_ENQUEUE_REJECTED = "review_enqueue_rejected"
    HANDOFF_ARTIFACT_REQUIRED = "handoff_artifact_required"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"
    PRODUCTION_MARKER_REJECTED = "production_marker_rejected"


@dataclass(frozen=True)
class AiSandboxReplayFrameRef:
    frame_id: str
    frame_kind: AiSandboxReplayFrameKind | None
    run_id: str
    round_index: int
    summary_fingerprint: str
    state_fingerprint: str
    actor_id: str | None = None
    source_event_id: str | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        frame_id: str,
        frame_kind: AiSandboxReplayFrameKind | str | None,
        run_id: str,
        round_index: int,
        summary_fingerprint: str,
        state_fingerprint: str,
        actor_id: str | None = None,
        source_event_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxReplayFrameRef":
        return cls(
            frame_id=_normalize_required_text(frame_id),
            frame_kind=_coerce_frame_kind(frame_kind),
            run_id=_normalize_required_text(run_id),
            round_index=int(round_index),
            actor_id=_normalize_optional_text(actor_id),
            source_event_id=_normalize_optional_text(source_event_id),
            summary_fingerprint=_normalize_required_text(summary_fingerprint),
            state_fingerprint=_normalize_required_text(state_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "frame_id": self.frame_id,
            "frame_kind": self.frame_kind.value if self.frame_kind else None,
            "run_id": self.run_id,
            "round_index": self.round_index,
            "actor_id": self.actor_id,
            "source_event_id": self.source_event_id,
            "summary_fingerprint": self.summary_fingerprint,
            "state_fingerprint": self.state_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxReplayTimelineIndex:
    index_id: str
    run_id: str
    frame_ids: tuple[str, ...]
    timeline_event_count: int
    actor_order: tuple[str, ...]
    index_fingerprint: str
    stop_reason: str | None = None
    metadata: Mapping[str, str] | None = None
    not_canonical_timeline: bool = True

    @classmethod
    def build(
        cls,
        *,
        index_id: str,
        run_id: str,
        frame_ids: Sequence[Any],
        timeline_event_count: int,
        actor_order: Sequence[Any],
        index_fingerprint: str,
        stop_reason: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_canonical_timeline: bool = True,
    ) -> "AiSandboxReplayTimelineIndex":
        return cls(
            index_id=_normalize_required_text(index_id),
            run_id=_normalize_required_text(run_id),
            frame_ids=_normalize_text_tuple(frame_ids),
            timeline_event_count=int(timeline_event_count),
            actor_order=_normalize_text_tuple(actor_order),
            stop_reason=_normalize_optional_text(stop_reason),
            index_fingerprint=_normalize_required_text(index_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_canonical_timeline=bool(not_canonical_timeline),
        )

    def to_payload(self) -> JsonObject:
        return {
            "index_id": self.index_id,
            "run_id": self.run_id,
            "frame_ids": list(self.frame_ids),
            "timeline_event_count": self.timeline_event_count,
            "actor_order": list(self.actor_order),
            "stop_reason": self.stop_reason,
            "index_fingerprint": self.index_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_canonical_timeline": self.not_canonical_timeline,
        }


@dataclass(frozen=True)
class AiSandboxObserverReplaySummary:
    summary_id: str
    run_id: str
    observer_report_id: str
    state_fingerprint: str
    frame_count: int
    public_summary_fingerprint: str
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True

    @classmethod
    def build(
        cls,
        *,
        summary_id: str,
        run_id: str,
        observer_report_id: str,
        state_fingerprint: str,
        frame_count: int,
        public_summary_fingerprint: str,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
    ) -> "AiSandboxObserverReplaySummary":
        return cls(
            summary_id=_normalize_required_text(summary_id),
            run_id=_normalize_required_text(run_id),
            observer_report_id=_normalize_required_text(observer_report_id),
            state_fingerprint=_normalize_required_text(state_fingerprint),
            frame_count=int(frame_count),
            public_summary_fingerprint=_normalize_required_text(public_summary_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
        )

    def to_payload(self) -> JsonObject:
        return {
            "summary_id": self.summary_id,
            "run_id": self.run_id,
            "observer_report_id": self.observer_report_id,
            "state_fingerprint": self.state_fingerprint,
            "frame_count": self.frame_count,
            "public_summary_fingerprint": self.public_summary_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
        }


@dataclass(frozen=True)
class AiSandboxReplayPackageRef:
    replay_package_id: str
    run_id: str
    manifest_id: str
    history_entry_id: str
    timeline_index_id: str
    package_fingerprint: str
    observer_summary_id: str | None = None
    pause_checkpoint_ids: tuple[str, ...] = ()
    replay_artifact_id: str | None = None
    frames: tuple[AiSandboxReplayFrameRef, ...] = ()
    metadata: Mapping[str, str] | None = None
    not_canonical_session_snapshot: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        replay_package_id: str,
        run_id: str,
        manifest_id: str,
        history_entry_id: str,
        timeline_index_id: str,
        package_fingerprint: str,
        observer_summary_id: str | None = None,
        pause_checkpoint_ids: Sequence[Any] = (),
        replay_artifact_id: str | None = None,
        frames: Sequence[AiSandboxReplayFrameRef] = (),
        metadata: Mapping[str, Any] | None = None,
        not_canonical_session_snapshot: bool = True,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxReplayPackageRef":
        return cls(
            replay_package_id=_normalize_required_text(replay_package_id),
            run_id=_normalize_required_text(run_id),
            manifest_id=_normalize_required_text(manifest_id),
            history_entry_id=_normalize_required_text(history_entry_id),
            timeline_index_id=_normalize_required_text(timeline_index_id),
            observer_summary_id=_normalize_optional_text(observer_summary_id),
            pause_checkpoint_ids=_normalize_text_tuple(pause_checkpoint_ids),
            replay_artifact_id=_normalize_optional_text(replay_artifact_id),
            package_fingerprint=_normalize_required_text(package_fingerprint),
            frames=tuple(frames),
            metadata=_normalize_metadata(metadata or {}),
            not_canonical_session_snapshot=bool(not_canonical_session_snapshot),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "replay_package_id": self.replay_package_id,
            "run_id": self.run_id,
            "manifest_id": self.manifest_id,
            "history_entry_id": self.history_entry_id,
            "timeline_index_id": self.timeline_index_id,
            "observer_summary_id": self.observer_summary_id,
            "pause_checkpoint_ids": list(self.pause_checkpoint_ids),
            "replay_artifact_id": self.replay_artifact_id,
            "package_fingerprint": self.package_fingerprint,
            "frames": [frame.to_payload() for frame in self.frames],
            "metadata": dict(self.metadata or {}),
            "not_canonical_session_snapshot": self.not_canonical_session_snapshot,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxExportArtifactRef:
    export_artifact_id: str
    kind: AiSandboxReplayExportKind | None
    path: str
    path_fingerprint: str
    content_fingerprint: str | None = None
    byte_size: int | None = None
    safe_to_share: bool = True
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        export_artifact_id: str,
        kind: AiSandboxReplayExportKind | str | None,
        path: str,
        path_fingerprint: str,
        content_fingerprint: str | None = None,
        byte_size: int | None = None,
        safe_to_share: bool = True,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxExportArtifactRef":
        return cls(
            export_artifact_id=_normalize_required_text(export_artifact_id),
            kind=_coerce_export_kind(kind),
            path=_normalize_required_text(path, _MAX_METADATA_VALUE_LENGTH),
            path_fingerprint=_normalize_required_text(path_fingerprint),
            content_fingerprint=_normalize_optional_text(content_fingerprint),
            byte_size=int(byte_size) if byte_size is not None else None,
            safe_to_share=bool(safe_to_share),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "export_artifact_id": self.export_artifact_id,
            "kind": self.kind.value if self.kind else None,
            "path": self.path,
            "path_fingerprint": self.path_fingerprint,
            "content_fingerprint": self.content_fingerprint,
            "byte_size": self.byte_size,
            "safe_to_share": self.safe_to_share,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True, kw_only=True)
class AiSandboxExportPackageManifest:
    export_package_id: str
    run_id: str
    source_manifest_id: str
    source_history_entry_id: str
    export_kind: AiSandboxReplayExportKind | None
    export_artifacts: tuple[AiSandboxExportArtifactRef, ...]
    export_fingerprint: str
    replay_package_ref: AiSandboxReplayPackageRef | None = None
    safety_scan_id: str | None = None
    review_handoff_ready: bool = False
    review_handoff_package_artifact_id: str | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    not_canonical_session_snapshot: bool = True
    canonical_state_mutated: bool = False
    creates_draft_action: bool = False
    creates_reviewed_action: bool = False
    creates_authoritative_action: bool = False
    db_written: bool = False
    table_loop_used: bool = False
    auto_approved: bool = False
    review_enqueued: bool = False

    @classmethod
    def build(
        cls,
        *,
        export_package_id: str,
        run_id: str,
        source_manifest_id: str,
        source_history_entry_id: str,
        export_kind: AiSandboxReplayExportKind | str | None,
        export_artifacts: Sequence[AiSandboxExportArtifactRef],
        export_fingerprint: str,
        replay_package_ref: AiSandboxReplayPackageRef | None = None,
        safety_scan_id: str | None = None,
        review_handoff_ready: bool = False,
        review_handoff_package_artifact_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        not_canonical_session_snapshot: bool = True,
        canonical_state_mutated: bool = False,
        creates_draft_action: bool = False,
        creates_reviewed_action: bool = False,
        creates_authoritative_action: bool = False,
        db_written: bool = False,
        table_loop_used: bool = False,
        auto_approved: bool = False,
        review_enqueued: bool = False,
    ) -> "AiSandboxExportPackageManifest":
        return cls(
            export_package_id=_normalize_required_text(export_package_id),
            run_id=_normalize_required_text(run_id),
            source_manifest_id=_normalize_required_text(source_manifest_id),
            source_history_entry_id=_normalize_required_text(source_history_entry_id),
            export_kind=_coerce_export_kind(export_kind),
            replay_package_ref=replay_package_ref,
            export_artifacts=tuple(export_artifacts),
            safety_scan_id=_normalize_optional_text(safety_scan_id),
            review_handoff_ready=bool(review_handoff_ready),
            review_handoff_package_artifact_id=_normalize_optional_text(
                review_handoff_package_artifact_id
            ),
            export_fingerprint=_normalize_required_text(export_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            not_canonical_session_snapshot=bool(not_canonical_session_snapshot),
            canonical_state_mutated=bool(canonical_state_mutated),
            creates_draft_action=bool(creates_draft_action),
            creates_reviewed_action=bool(creates_reviewed_action),
            creates_authoritative_action=bool(creates_authoritative_action),
            db_written=bool(db_written),
            table_loop_used=bool(table_loop_used),
            auto_approved=bool(auto_approved),
            review_enqueued=bool(review_enqueued),
        )

    def to_payload(self) -> JsonObject:
        return {
            "export_package_id": self.export_package_id,
            "run_id": self.run_id,
            "source_manifest_id": self.source_manifest_id,
            "source_history_entry_id": self.source_history_entry_id,
            "export_kind": self.export_kind.value if self.export_kind else None,
            "replay_package_ref": (
                self.replay_package_ref.to_payload() if self.replay_package_ref else None
            ),
            "export_artifacts": [artifact.to_payload() for artifact in self.export_artifacts],
            "safety_scan_id": self.safety_scan_id,
            "review_handoff_ready": self.review_handoff_ready,
            "review_handoff_package_artifact_id": self.review_handoff_package_artifact_id,
            "export_fingerprint": self.export_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "not_canonical_session_snapshot": self.not_canonical_session_snapshot,
            "canonical_state_mutated": self.canonical_state_mutated,
            "creates_draft_action": self.creates_draft_action,
            "creates_reviewed_action": self.creates_reviewed_action,
            "creates_authoritative_action": self.creates_authoritative_action,
            "db_written": self.db_written,
            "table_loop_used": self.table_loop_used,
            "auto_approved": self.auto_approved,
            "review_enqueued": self.review_enqueued,
        }


@dataclass(frozen=True)
class AiSandboxReplayExportValidationViolation:
    code: AiSandboxReplayExportViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxReplayExportValidationSeverity = (
        AiSandboxReplayExportValidationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxReplayExportValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxReplayExportValidationViolation, ...]
    warnings: tuple[AiSandboxReplayExportValidationViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None

    @property
    def errors(self) -> tuple[AiSandboxReplayExportValidationViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
        }


class AiSandboxReplayExportPolicy:
    def validate_replay_package(
        self,
        package: AiSandboxReplayPackageRef,
    ) -> AiSandboxReplayExportValidationResult:
        errors: list[AiSandboxReplayExportValidationViolation] = []
        _validate_replay_package_required_fields(package, errors)
        _validate_replay_package_authority_flags(package, errors)
        _validate_replay_frames(package, errors)
        _validate_marker_fields(_replay_package_marker_fields(package), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(package.metadata or {}),
        )

    def validate_export_manifest(
        self,
        manifest: AiSandboxExportPackageManifest,
    ) -> AiSandboxReplayExportValidationResult:
        errors: list[AiSandboxReplayExportValidationViolation] = []
        _validate_export_required_fields(manifest, errors)
        _validate_export_artifacts(manifest, errors)
        _validate_export_authority_flags(manifest, errors)
        _validate_handoff_boundary(manifest, errors)
        if manifest.replay_package_ref is not None:
            errors.extend(self.validate_replay_package(manifest.replay_package_ref).violations)
        _validate_marker_fields(_export_manifest_marker_fields(manifest), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(manifest.metadata or {}),
        )

    def validate_timeline_index(
        self,
        index: AiSandboxReplayTimelineIndex,
    ) -> AiSandboxReplayExportValidationResult:
        errors: list[AiSandboxReplayExportValidationViolation] = []
        seen: set[str] = set()
        for frame_id in index.frame_ids:
            if frame_id in seen:
                errors.append(
                    _error(
                        AiSandboxReplayExportViolationCode.DUPLICATE_TIMELINE_FRAME_ID,
                        "Timeline replay index frame ids must be unique.",
                        "frame_ids",
                    )
                )
            seen.add(frame_id)
        if not index.not_canonical_timeline:
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.CANONICAL_TIMELINE_REJECTED,
                    "Replay timeline index is not a canonical timeline.",
                    "not_canonical_timeline",
                )
            )
        _validate_marker_fields(_timeline_index_marker_fields(index), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(index.metadata or {}),
        )

    def compute_replay_package_fingerprint(
        self,
        package: AiSandboxReplayPackageRef,
    ) -> str:
        payload = package.to_payload()
        payload["package_fingerprint"] = ""
        return stable_fingerprint(payload)

    def compute_export_fingerprint(
        self,
        manifest: AiSandboxExportPackageManifest,
    ) -> str:
        payload = manifest.to_payload()
        payload["export_fingerprint"] = ""
        return stable_fingerprint(payload)

    def build_timeline_index(
        self,
        frames: Sequence[AiSandboxReplayFrameRef],
    ) -> AiSandboxReplayTimelineIndex:
        normalized_frames = tuple(frames)
        run_id = normalized_frames[0].run_id if normalized_frames else ""
        frame_ids = tuple(frame.frame_id for frame in normalized_frames)
        actor_order = tuple(
            actor_id
            for actor_id in (
                frame.actor_id for frame in normalized_frames if frame.actor_id is not None
            )
            if actor_id
        )
        payload = {
            "run_id": run_id,
            "frame_ids": list(frame_ids),
            "timeline_event_count": len(normalized_frames),
            "actor_order": list(actor_order),
        }
        return AiSandboxReplayTimelineIndex.build(
            index_id=f"timeline-index-{run_id or 'empty'}",
            run_id=run_id,
            frame_ids=frame_ids,
            timeline_event_count=len(normalized_frames),
            actor_order=actor_order,
            stop_reason=None,
            index_fingerprint=stable_fingerprint(payload),
            metadata={"source": "ai_sandbox_replay_export_contract"},
            not_canonical_timeline=True,
        )


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate_replay_package_required_fields(
    package: AiSandboxReplayPackageRef,
    errors: list[AiSandboxReplayExportValidationViolation],
) -> None:
    required = (
        (
            package.replay_package_id,
            AiSandboxReplayExportViolationCode.MISSING_REPLAY_PACKAGE_ID,
            "replay_package_id is required.",
            "replay_package_id",
        ),
        (
            package.run_id,
            AiSandboxReplayExportViolationCode.MISSING_RUN_ID,
            "run_id is required.",
            "run_id",
        ),
        (
            package.manifest_id,
            AiSandboxReplayExportViolationCode.MISSING_MANIFEST_ID,
            "manifest_id is required.",
            "manifest_id",
        ),
        (
            package.history_entry_id,
            AiSandboxReplayExportViolationCode.MISSING_HISTORY_ENTRY_ID,
            "history_entry_id is required.",
            "history_entry_id",
        ),
        (
            package.timeline_index_id,
            AiSandboxReplayExportViolationCode.MISSING_TIMELINE_INDEX_ID,
            "timeline_index_id is required.",
            "timeline_index_id",
        ),
    )
    for value, code, message, field in required:
        if not value:
            errors.append(_error(code, message, field))


def _validate_replay_package_authority_flags(
    package: AiSandboxReplayPackageRef,
    errors: list[AiSandboxReplayExportValidationViolation],
) -> None:
    if not package.not_canonical_session_snapshot:
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.CANONICAL_SESSION_SNAPSHOT_REJECTED,
                "Replay package is not a canonical session snapshot.",
                "not_canonical_session_snapshot",
            )
        )
    if not package.not_authoritative:
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.NOT_AUTHORITATIVE_REQUIRED,
                "Replay package must remain not_authoritative=True.",
                "not_authoritative",
            )
        )
    if package.canonical_state_mutated:
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.CANONICAL_MUTATION_REJECTED,
                "Replay package cannot mutate canonical state.",
                "canonical_state_mutated",
            )
        )


def _validate_replay_frames(
    package: AiSandboxReplayPackageRef,
    errors: list[AiSandboxReplayExportValidationViolation],
) -> None:
    seen: set[str] = set()
    for frame in package.frames:
        if frame.frame_id in seen:
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.DUPLICATE_REPLAY_FRAME_ID,
                    "Replay frame ids must be unique.",
                    "frames",
                )
            )
        seen.add(frame.frame_id)
        if frame.run_id != package.run_id:
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.REPLAY_FRAME_RUN_ID_MISMATCH,
                    "Replay frame run_id must match replay package run_id.",
                    f"frames.{frame.frame_id}.run_id",
                )
            )
        if not frame.not_authoritative:
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.REPLAY_FRAME_NOT_AUTHORITATIVE_REQUIRED,
                    "Replay frames must remain not_authoritative=True.",
                    f"frames.{frame.frame_id}.not_authoritative",
                )
            )
        if frame.canonical_state_mutated:
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.REPLAY_FRAME_CANONICAL_MUTATION_REJECTED,
                    "Replay frames cannot mutate canonical state.",
                    f"frames.{frame.frame_id}.canonical_state_mutated",
                )
            )


def _validate_export_required_fields(
    manifest: AiSandboxExportPackageManifest,
    errors: list[AiSandboxReplayExportValidationViolation],
) -> None:
    if not manifest.export_package_id:
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.MISSING_EXPORT_PACKAGE_ID,
                "export_package_id is required.",
                "export_package_id",
            )
        )
    if not manifest.source_manifest_id:
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.MISSING_SOURCE_MANIFEST_ID,
                "source_manifest_id is required.",
                "source_manifest_id",
            )
        )
    if not manifest.source_history_entry_id:
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.MISSING_SOURCE_HISTORY_ENTRY_ID,
                "source_history_entry_id is required.",
                "source_history_entry_id",
            )
        )
    if manifest.export_kind is None:
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.MISSING_EXPORT_KIND,
                "export_kind is required.",
                "export_kind",
            )
        )


def _validate_export_artifacts(
    manifest: AiSandboxExportPackageManifest,
    errors: list[AiSandboxReplayExportValidationViolation],
) -> None:
    seen: set[str] = set()
    for artifact in manifest.export_artifacts:
        if artifact.export_artifact_id in seen:
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.DUPLICATE_EXPORT_ARTIFACT_ID,
                    "Export artifact ids must be unique.",
                    "export_artifacts",
                )
            )
        seen.add(artifact.export_artifact_id)
        _validate_export_artifact_path(artifact, errors)


def _validate_export_artifact_path(
    artifact: AiSandboxExportArtifactRef,
    errors: list[AiSandboxReplayExportValidationViolation],
) -> None:
    normalized = artifact.path.replace("\\", "/")
    if _contains_production_db_marker(normalized.casefold()):
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.PRODUCTION_DB_PATH_REJECTED,
                "Production DB path is forbidden.",
                f"export_artifacts.{artifact.export_artifact_id}.path",
            )
        )
    if not _safe_artifact_path(normalized):
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.INVALID_EXPORT_ARTIFACT_PATH,
                "Export artifact path must be a safe relative tmp/build-artifacts path.",
                f"export_artifacts.{artifact.export_artifact_id}.path",
            )
        )


def _validate_export_authority_flags(
    manifest: AiSandboxExportPackageManifest,
    errors: list[AiSandboxReplayExportValidationViolation],
) -> None:
    flag_checks = (
        (
            not manifest.not_authoritative,
            AiSandboxReplayExportViolationCode.NOT_AUTHORITATIVE_REQUIRED,
            "Export manifest must remain not_authoritative=True.",
            "not_authoritative",
        ),
        (
            not manifest.not_canonical_session_snapshot,
            AiSandboxReplayExportViolationCode.CANONICAL_SESSION_SNAPSHOT_REJECTED,
            "Export manifest is not a canonical session snapshot.",
            "not_canonical_session_snapshot",
        ),
        (
            manifest.canonical_state_mutated,
            AiSandboxReplayExportViolationCode.CANONICAL_MUTATION_REJECTED,
            "Export manifest cannot mutate canonical state.",
            "canonical_state_mutated",
        ),
        (
            manifest.creates_draft_action,
            AiSandboxReplayExportViolationCode.DRAFT_ACTION_CREATION_REJECTED,
            "Export manifest cannot create DraftAction.",
            "creates_draft_action",
        ),
        (
            manifest.creates_reviewed_action,
            AiSandboxReplayExportViolationCode.REVIEWED_ACTION_CREATION_REJECTED,
            "Export manifest cannot create ReviewedAction.",
            "creates_reviewed_action",
        ),
        (
            manifest.creates_authoritative_action,
            AiSandboxReplayExportViolationCode.AUTHORITATIVE_ACTION_CREATION_REJECTED,
            "Export manifest cannot create authoritative action.",
            "creates_authoritative_action",
        ),
        (
            manifest.db_written,
            AiSandboxReplayExportViolationCode.DB_WRITE_REJECTED,
            "Export manifest cannot represent DB writes.",
            "db_written",
        ),
        (
            manifest.table_loop_used,
            AiSandboxReplayExportViolationCode.TABLE_LOOP_REJECTED,
            "Export manifest cannot represent table-loop usage.",
            "table_loop_used",
        ),
        (
            manifest.auto_approved,
            AiSandboxReplayExportViolationCode.AUTO_APPROVE_REJECTED,
            "Export manifest cannot represent auto approval.",
            "auto_approved",
        ),
        (
            manifest.review_enqueued,
            AiSandboxReplayExportViolationCode.REVIEW_ENQUEUE_REJECTED,
            "Export manifest cannot enqueue review.",
            "review_enqueued",
        ),
    )
    for failed, code, message, field in flag_checks:
        if failed:
            errors.append(_error(code, message, field))


def _validate_handoff_boundary(
    manifest: AiSandboxExportPackageManifest,
    errors: list[AiSandboxReplayExportValidationViolation],
) -> None:
    if manifest.review_handoff_ready and not manifest.review_handoff_package_artifact_id:
        errors.append(
            _error(
                AiSandboxReplayExportViolationCode.HANDOFF_ARTIFACT_REQUIRED,
                "Handoff-ready export requires handoff package artifact id.",
                "review_handoff_package_artifact_id",
            )
        )


def _replay_package_marker_fields(
    package: AiSandboxReplayPackageRef,
) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("replay_package_id", package.replay_package_id),
        ("run_id", package.run_id),
        ("manifest_id", package.manifest_id),
        ("history_entry_id", package.history_entry_id),
        ("timeline_index_id", package.timeline_index_id),
        ("observer_summary_id", package.observer_summary_id or ""),
        ("replay_artifact_id", package.replay_artifact_id or ""),
        *_metadata_fields("metadata", package.metadata or {}),
    ]
    for frame in package.frames:
        fields.extend(_frame_marker_fields(frame))
    return tuple(fields)


def _frame_marker_fields(frame: AiSandboxReplayFrameRef) -> tuple[tuple[str, str], ...]:
    return (
        ("frame_id", frame.frame_id),
        ("run_id", frame.run_id),
        ("actor_id", frame.actor_id or ""),
        ("source_event_id", frame.source_event_id or ""),
        *_metadata_fields("frame.metadata", frame.metadata or {}),
    )


def _timeline_index_marker_fields(
    index: AiSandboxReplayTimelineIndex,
) -> tuple[tuple[str, str], ...]:
    return (
        ("index_id", index.index_id),
        ("run_id", index.run_id),
        ("stop_reason", index.stop_reason or ""),
        *_metadata_fields("metadata", index.metadata or {}),
    )


def _export_manifest_marker_fields(
    manifest: AiSandboxExportPackageManifest,
) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("export_package_id", manifest.export_package_id),
        ("run_id", manifest.run_id),
        ("source_manifest_id", manifest.source_manifest_id),
        ("source_history_entry_id", manifest.source_history_entry_id),
        ("review_handoff_package_artifact_id", manifest.review_handoff_package_artifact_id or ""),
        *_metadata_fields("metadata", manifest.metadata or {}),
    ]
    for artifact in manifest.export_artifacts:
        fields.append((f"export_artifacts.{artifact.export_artifact_id}.path", artifact.path))
        fields.extend(
            _metadata_fields(
                f"export_artifacts.{artifact.export_artifact_id}.metadata",
                artifact.metadata or {},
            )
        )
    if manifest.replay_package_ref is not None:
        fields.extend(_replay_package_marker_fields(manifest.replay_package_ref))
    return tuple(fields)


def _validate_marker_fields(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxReplayExportValidationViolation],
) -> None:
    for field, value in fields:
        lowered = value.casefold()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.RAW_MARKER_REJECTED,
                    "Raw context/provider/model/session markers are forbidden.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.SECRET_MARKER_REJECTED,
                    "Private or secret markers are forbidden.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Authoritative or canonical mutation markers are forbidden.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
                    "Review enqueue, approve, or table-loop markers are forbidden.",
                    field,
                )
            )
        if _contains_production_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.PRODUCTION_MARKER_REJECTED,
                    "Production/autonomous wording markers are forbidden.",
                    field,
                )
            )
        if _contains_production_db_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportViolationCode.PRODUCTION_DB_PATH_REJECTED,
                    "Production DB path is forbidden.",
                    field,
                )
            )


def _safe_artifact_path(path: str) -> bool:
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


def _coerce_export_kind(
    value: AiSandboxReplayExportKind | str | None,
) -> AiSandboxReplayExportKind | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxReplayExportKind)
        else AiSandboxReplayExportKind(str(value))
    )


def _coerce_frame_kind(
    value: AiSandboxReplayFrameKind | str | None,
) -> AiSandboxReplayFrameKind | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxReplayFrameKind)
        else AiSandboxReplayFrameKind(str(value))
    )


def _error(
    code: AiSandboxReplayExportViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxReplayExportValidationViolation:
    return AiSandboxReplayExportValidationViolation(
        code=code,
        message=message,
        field=field,
    )


def _validation_result(
    errors: Sequence[AiSandboxReplayExportValidationViolation],
    *,
    sanitized_metadata: Mapping[str, str],
) -> AiSandboxReplayExportValidationResult:
    return AiSandboxReplayExportValidationResult(
        is_valid=not errors,
        violations=tuple(errors),
        sanitized_metadata=sanitized_metadata,
    )
