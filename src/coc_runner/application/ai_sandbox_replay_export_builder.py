from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_replay_export_contract import (
    AiSandboxExportPackageManifest,
    AiSandboxObserverReplaySummary,
    AiSandboxReplayExportKind,
    AiSandboxReplayExportPolicy,
    AiSandboxReplayFrameKind,
    AiSandboxReplayFrameRef,
    AiSandboxReplayPackageRef,
    AiSandboxReplayTimelineIndex,
    stable_fingerprint,
)


JsonObject = dict[str, Any]

_MAX_LABEL_LENGTH = 180
_MAX_METADATA_ITEMS = 32
_MAX_METADATA_VALUE_LENGTH = 280


class AiSandboxReplayExportBuildViolationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class AiSandboxReplayExportBuildViolationCode(StrEnum):
    MISSING_RUN_ID = "missing_run_id"
    MISSING_SOURCE_MANIFEST_ID = "missing_source_manifest_id"
    MISSING_SOURCE_HISTORY_ENTRY_ID = "missing_source_history_entry_id"
    MISSING_SOURCE_STATE = "missing_source_state"
    SOURCE_STATE_NOT_AUTHORITATIVE_REQUIRED = "source_state_not_authoritative_required"
    SOURCE_STATE_CANONICAL_MUTATION_REJECTED = "source_state_canonical_mutation_rejected"
    REQUEST_NOT_AUTHORITATIVE_REQUIRED = "request_not_authoritative_required"
    REQUEST_CANONICAL_MUTATION_REJECTED = "request_canonical_mutation_rejected"
    DUPLICATE_REPLAY_FRAME_ID = "duplicate_replay_frame_id"
    REPLAY_FRAME_RUN_ID_MISMATCH = "replay_frame_run_id_mismatch"
    REPLAY_FRAME_NOT_AUTHORITATIVE_REQUIRED = "replay_frame_not_authoritative_required"
    REPLAY_FRAME_CANONICAL_MUTATION_REJECTED = "replay_frame_canonical_mutation_rejected"
    DUPLICATE_TIMELINE_FRAME_ID = "duplicate_timeline_frame_id"
    REPLAY_PACKAGE_NOT_AUTHORITATIVE_REQUIRED = "replay_package_not_authoritative_required"
    REPLAY_PACKAGE_CANONICAL_SNAPSHOT_REJECTED = "replay_package_canonical_snapshot_rejected"
    REPLAY_PACKAGE_CANONICAL_MUTATION_REJECTED = "replay_package_canonical_mutation_rejected"
    EXPORT_MANIFEST_NOT_AUTHORITATIVE_REQUIRED = "export_manifest_not_authoritative_required"
    EXPORT_MANIFEST_CANONICAL_SNAPSHOT_REJECTED = "export_manifest_canonical_snapshot_rejected"
    EXPORT_MANIFEST_CANONICAL_MUTATION_REJECTED = "export_manifest_canonical_mutation_rejected"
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
class AiSandboxReplayExportSourceEventRef:
    event_id: str
    round_index: int
    actor_id: str | None
    summary_fingerprint: str
    state_fingerprint: str | None = None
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
        summary_fingerprint: str,
        state_fingerprint: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxReplayExportSourceEventRef":
        return cls(
            event_id=_normalize_required_text(event_id),
            round_index=int(round_index),
            actor_id=_normalize_optional_text(actor_id),
            summary_fingerprint=_normalize_required_text(summary_fingerprint),
            state_fingerprint=_normalize_optional_text(state_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "event_id": self.event_id,
            "round_index": self.round_index,
            "actor_id": self.actor_id,
            "summary_fingerprint": self.summary_fingerprint,
            "state_fingerprint": self.state_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxReplayExportMemoryEntryRef:
    memory_id: str
    summary_fingerprint: str
    source_event_ids: tuple[str, ...] = ()
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        memory_id: str,
        summary_fingerprint: str,
        source_event_ids: Sequence[Any] = (),
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxReplayExportMemoryEntryRef":
        return cls(
            memory_id=_normalize_required_text(memory_id),
            summary_fingerprint=_normalize_required_text(summary_fingerprint),
            source_event_ids=_normalize_text_tuple(source_event_ids),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "memory_id": self.memory_id,
            "summary_fingerprint": self.summary_fingerprint,
            "source_event_ids": list(self.source_event_ids),
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxReplayExportObserverSnapshotRef:
    observer_report_id: str
    state_fingerprint: str
    public_summary_fingerprint: str
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True

    @classmethod
    def build(
        cls,
        *,
        observer_report_id: str,
        state_fingerprint: str,
        public_summary_fingerprint: str,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
    ) -> "AiSandboxReplayExportObserverSnapshotRef":
        return cls(
            observer_report_id=_normalize_required_text(observer_report_id),
            state_fingerprint=_normalize_required_text(state_fingerprint),
            public_summary_fingerprint=_normalize_required_text(
                public_summary_fingerprint
            ),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
        )

    def to_payload(self) -> JsonObject:
        return {
            "observer_report_id": self.observer_report_id,
            "state_fingerprint": self.state_fingerprint,
            "public_summary_fingerprint": self.public_summary_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
        }


@dataclass(frozen=True)
class AiSandboxReplayExportPauseCheckpointRef:
    checkpoint_id: str
    state_fingerprint: str
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    not_canonical_session_snapshot: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        checkpoint_id: str,
        state_fingerprint: str,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        not_canonical_session_snapshot: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxReplayExportPauseCheckpointRef":
        return cls(
            checkpoint_id=_normalize_required_text(checkpoint_id),
            state_fingerprint=_normalize_required_text(state_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            not_canonical_session_snapshot=bool(not_canonical_session_snapshot),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "checkpoint_id": self.checkpoint_id,
            "state_fingerprint": self.state_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "not_canonical_session_snapshot": self.not_canonical_session_snapshot,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxReplayExportSourceState:
    run_id: str
    state_fingerprint: str
    timeline_event_refs: tuple[AiSandboxReplayExportSourceEventRef, ...] = ()
    memory_entry_refs: tuple[AiSandboxReplayExportMemoryEntryRef, ...] = ()
    observer_report_snapshot_ref: AiSandboxReplayExportObserverSnapshotRef | None = None
    stop_reason: str | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        run_id: str,
        state_fingerprint: str,
        timeline_event_refs: Sequence[AiSandboxReplayExportSourceEventRef] = (),
        memory_entry_refs: Sequence[AiSandboxReplayExportMemoryEntryRef] = (),
        observer_report_snapshot_ref: AiSandboxReplayExportObserverSnapshotRef | None = None,
        stop_reason: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxReplayExportSourceState":
        return cls(
            run_id=_normalize_required_text(run_id),
            state_fingerprint=_normalize_required_text(state_fingerprint),
            timeline_event_refs=tuple(timeline_event_refs),
            memory_entry_refs=tuple(memory_entry_refs),
            observer_report_snapshot_ref=observer_report_snapshot_ref,
            stop_reason=_normalize_optional_text(stop_reason),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "run_id": self.run_id,
            "state_fingerprint": self.state_fingerprint,
            "timeline_event_refs": [
                event.to_payload() for event in self.timeline_event_refs
            ],
            "memory_entry_refs": [
                memory.to_payload() for memory in self.memory_entry_refs
            ],
            "observer_report_snapshot_ref": (
                self.observer_report_snapshot_ref.to_payload()
                if self.observer_report_snapshot_ref
                else None
            ),
            "stop_reason": self.stop_reason,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxReplayExportBuildRequest:
    run_id: str
    source_manifest_id: str
    source_history_entry_id: str
    source_state: AiSandboxReplayExportSourceState | None
    pause_checkpoint_refs: tuple[AiSandboxReplayExportPauseCheckpointRef, ...] = ()
    export_kind: AiSandboxReplayExportKind | None = (
        AiSandboxReplayExportKind.EXPORT_PACKAGE
    )
    review_handoff_ready: bool = False
    review_handoff_package_artifact_id: str | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        run_id: str,
        source_manifest_id: str,
        source_history_entry_id: str,
        source_state: AiSandboxReplayExportSourceState | None,
        pause_checkpoint_refs: Sequence[AiSandboxReplayExportPauseCheckpointRef] = (),
        export_kind: AiSandboxReplayExportKind | str | None = (
            AiSandboxReplayExportKind.EXPORT_PACKAGE
        ),
        review_handoff_ready: bool = False,
        review_handoff_package_artifact_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxReplayExportBuildRequest":
        return cls(
            run_id=_normalize_required_text(run_id),
            source_manifest_id=_normalize_required_text(source_manifest_id),
            source_history_entry_id=_normalize_required_text(source_history_entry_id),
            source_state=source_state,
            pause_checkpoint_refs=tuple(pause_checkpoint_refs),
            export_kind=_coerce_export_kind(export_kind),
            review_handoff_ready=bool(review_handoff_ready),
            review_handoff_package_artifact_id=_normalize_optional_text(
                review_handoff_package_artifact_id
            ),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "run_id": self.run_id,
            "source_manifest_id": self.source_manifest_id,
            "source_history_entry_id": self.source_history_entry_id,
            "source_state": self.source_state.to_payload() if self.source_state else None,
            "pause_checkpoint_refs": [
                checkpoint.to_payload() for checkpoint in self.pause_checkpoint_refs
            ],
            "export_kind": self.export_kind.value if self.export_kind else None,
            "review_handoff_ready": self.review_handoff_ready,
            "review_handoff_package_artifact_id": (
                self.review_handoff_package_artifact_id
            ),
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxReplayExportBuildViolation:
    code: AiSandboxReplayExportBuildViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxReplayExportBuildViolationSeverity = (
        AiSandboxReplayExportBuildViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxReplayExportBuildValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxReplayExportBuildViolation, ...]
    warnings: tuple[AiSandboxReplayExportBuildViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None

    @property
    def errors(self) -> tuple[AiSandboxReplayExportBuildViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxReplayExportBuildResult:
    replay_frames: tuple[AiSandboxReplayFrameRef, ...]
    timeline_index: AiSandboxReplayTimelineIndex | None
    observer_replay_summary: AiSandboxObserverReplaySummary | None
    replay_package_ref: AiSandboxReplayPackageRef | None
    export_package_manifest: AiSandboxExportPackageManifest | None
    validation_result: AiSandboxReplayExportBuildValidationResult
    build_fingerprint: str
    safe_metadata: Mapping[str, str]

    def to_payload(self) -> JsonObject:
        return {
            "replay_frames": [frame.to_payload() for frame in self.replay_frames],
            "timeline_index": (
                self.timeline_index.to_payload() if self.timeline_index else None
            ),
            "observer_replay_summary": (
                self.observer_replay_summary.to_payload()
                if self.observer_replay_summary
                else None
            ),
            "replay_package_ref": (
                self.replay_package_ref.to_payload() if self.replay_package_ref else None
            ),
            "export_package_manifest": (
                self.export_package_manifest.to_payload()
                if self.export_package_manifest
                else None
            ),
            "validation_result": self.validation_result.to_payload(),
            "build_fingerprint": self.build_fingerprint,
            "safe_metadata": dict(self.safe_metadata),
        }


class AiSandboxReplayExportBuilder:
    def __init__(self) -> None:
        self._policy = AiSandboxReplayExportPolicy()

    def build_replay_frames(
        self,
        request: AiSandboxReplayExportBuildRequest,
    ) -> tuple[AiSandboxReplayFrameRef, ...]:
        source_state = request.source_state
        if source_state is None:
            return ()

        frames: list[AiSandboxReplayFrameRef] = []
        for index, event in enumerate(source_state.timeline_event_refs):
            frames.append(
                AiSandboxReplayFrameRef.build(
                    frame_id=_frame_id(request.run_id, index, event.event_id),
                    frame_kind=AiSandboxReplayFrameKind.TIMELINE_EVENT,
                    run_id=request.run_id,
                    round_index=event.round_index,
                    actor_id=event.actor_id,
                    source_event_id=event.event_id,
                    summary_fingerprint=event.summary_fingerprint,
                    state_fingerprint=(
                        event.state_fingerprint or source_state.state_fingerprint
                    ),
                    metadata={
                        "source": "synthetic_timeline_event",
                        "source_event_id": event.event_id,
                    },
                    not_authoritative=True,
                    canonical_state_mutated=False,
                )
            )

        if source_state.observer_report_snapshot_ref is not None:
            observer = source_state.observer_report_snapshot_ref
            frames.append(
                AiSandboxReplayFrameRef.build(
                    frame_id=f"replay-frame-{request.run_id}-observer",
                    frame_kind=AiSandboxReplayFrameKind.OBSERVER_SUMMARY,
                    run_id=request.run_id,
                    round_index=_last_round_index(frames),
                    actor_id=None,
                    source_event_id=observer.observer_report_id,
                    summary_fingerprint=observer.public_summary_fingerprint,
                    state_fingerprint=observer.state_fingerprint,
                    metadata={"source": "observer_report_snapshot"},
                    not_authoritative=True,
                    canonical_state_mutated=False,
                )
            )

        for index, checkpoint in enumerate(request.pause_checkpoint_refs):
            frames.append(
                AiSandboxReplayFrameRef.build(
                    frame_id=f"replay-frame-{request.run_id}-pause-{index:04d}",
                    frame_kind=AiSandboxReplayFrameKind.PAUSE_CHECKPOINT,
                    run_id=request.run_id,
                    round_index=_last_round_index(frames),
                    actor_id=None,
                    source_event_id=checkpoint.checkpoint_id,
                    summary_fingerprint=stable_fingerprint(
                        {
                            "checkpoint_id": checkpoint.checkpoint_id,
                            "state_fingerprint": checkpoint.state_fingerprint,
                        }
                    ),
                    state_fingerprint=checkpoint.state_fingerprint,
                    metadata={"source": "pause_checkpoint_ref"},
                    not_authoritative=True,
                    canonical_state_mutated=False,
                )
            )

        if source_state.stop_reason:
            frames.append(
                AiSandboxReplayFrameRef.build(
                    frame_id=f"replay-frame-{request.run_id}-stop",
                    frame_kind=AiSandboxReplayFrameKind.STOP_REASON,
                    run_id=request.run_id,
                    round_index=_last_round_index(frames),
                    actor_id=None,
                    source_event_id=None,
                    summary_fingerprint=stable_fingerprint(
                        {"stop_reason": source_state.stop_reason}
                    ),
                    state_fingerprint=source_state.state_fingerprint,
                    metadata={"source": "stop_reason"},
                    not_authoritative=True,
                    canonical_state_mutated=False,
                )
            )

        return tuple(frames)

    def build_timeline_index(
        self,
        frames: Sequence[AiSandboxReplayFrameRef],
        *,
        run_id: str,
        stop_reason: str | None = None,
    ) -> AiSandboxReplayTimelineIndex:
        normalized_frames = tuple(frames)
        frame_ids = tuple(frame.frame_id for frame in normalized_frames)
        actor_order = _stable_actor_order(normalized_frames)
        timeline_event_count = sum(
            1
            for frame in normalized_frames
            if frame.frame_kind == AiSandboxReplayFrameKind.TIMELINE_EVENT
        )
        payload = {
            "run_id": run_id,
            "frame_ids": list(frame_ids),
            "timeline_event_count": timeline_event_count,
            "actor_order": list(actor_order),
            "stop_reason": stop_reason,
        }
        return AiSandboxReplayTimelineIndex.build(
            index_id=f"timeline-index-{run_id or 'missing'}",
            run_id=run_id,
            frame_ids=frame_ids,
            timeline_event_count=timeline_event_count,
            actor_order=actor_order,
            stop_reason=stop_reason,
            index_fingerprint=stable_fingerprint(payload),
            metadata={"source": "ai_sandbox_replay_export_builder"},
            not_canonical_timeline=True,
        )

    def build_observer_summary(
        self,
        request: AiSandboxReplayExportBuildRequest,
        frames: Sequence[AiSandboxReplayFrameRef],
    ) -> AiSandboxObserverReplaySummary | None:
        source_state = request.source_state
        if source_state is None or source_state.observer_report_snapshot_ref is None:
            return None
        observer = source_state.observer_report_snapshot_ref
        return AiSandboxObserverReplaySummary.build(
            summary_id=f"observer-replay-summary-{request.run_id}",
            run_id=request.run_id,
            observer_report_id=observer.observer_report_id,
            state_fingerprint=observer.state_fingerprint,
            frame_count=len(tuple(frames)),
            public_summary_fingerprint=observer.public_summary_fingerprint,
            metadata={"source": "ai_sandbox_replay_export_builder"},
            not_authoritative=True,
        )

    def build_replay_package(
        self,
        request: AiSandboxReplayExportBuildRequest,
        frames: Sequence[AiSandboxReplayFrameRef],
        timeline_index: AiSandboxReplayTimelineIndex,
        observer_summary: AiSandboxObserverReplaySummary | None,
    ) -> AiSandboxReplayPackageRef:
        package = AiSandboxReplayPackageRef.build(
            replay_package_id=f"replay-package-{request.run_id}",
            run_id=request.run_id,
            manifest_id=request.source_manifest_id,
            history_entry_id=request.source_history_entry_id,
            timeline_index_id=timeline_index.index_id,
            observer_summary_id=(
                observer_summary.summary_id if observer_summary is not None else None
            ),
            pause_checkpoint_ids=(
                checkpoint.checkpoint_id for checkpoint in request.pause_checkpoint_refs
            ),
            replay_artifact_id=None,
            frames=tuple(frames),
            package_fingerprint="pending",
            metadata={"source": "ai_sandbox_replay_export_builder"},
            not_canonical_session_snapshot=True,
            not_authoritative=True,
            canonical_state_mutated=False,
        )
        return AiSandboxReplayPackageRef.build(
            replay_package_id=package.replay_package_id,
            run_id=package.run_id,
            manifest_id=package.manifest_id,
            history_entry_id=package.history_entry_id,
            timeline_index_id=package.timeline_index_id,
            observer_summary_id=package.observer_summary_id,
            pause_checkpoint_ids=package.pause_checkpoint_ids,
            replay_artifact_id=package.replay_artifact_id,
            frames=package.frames,
            package_fingerprint=self._policy.compute_replay_package_fingerprint(package),
            metadata=package.metadata,
            not_canonical_session_snapshot=True,
            not_authoritative=True,
            canonical_state_mutated=False,
        )

    def build_export_manifest(
        self,
        request: AiSandboxReplayExportBuildRequest,
        replay_package: AiSandboxReplayPackageRef,
    ) -> AiSandboxExportPackageManifest:
        manifest = AiSandboxExportPackageManifest.build(
            export_package_id=f"export-package-{request.run_id}",
            run_id=request.run_id,
            source_manifest_id=request.source_manifest_id,
            source_history_entry_id=request.source_history_entry_id,
            export_kind=request.export_kind,
            replay_package_ref=replay_package,
            export_artifacts=(),
            safety_scan_id=f"safety-scan-{request.run_id}",
            review_handoff_ready=request.review_handoff_ready,
            review_handoff_package_artifact_id=(
                request.review_handoff_package_artifact_id
            ),
            export_fingerprint="pending",
            metadata={
                "source": "ai_sandbox_replay_export_builder",
                "artifact_only": "true",
            },
            not_authoritative=True,
            not_canonical_session_snapshot=True,
            canonical_state_mutated=False,
            creates_draft_action=False,
            creates_reviewed_action=False,
            creates_authoritative_action=False,
            db_written=False,
            table_loop_used=False,
            auto_approved=False,
            review_enqueued=False,
        )
        return AiSandboxExportPackageManifest.build(
            export_package_id=manifest.export_package_id,
            run_id=manifest.run_id,
            source_manifest_id=manifest.source_manifest_id,
            source_history_entry_id=manifest.source_history_entry_id,
            export_kind=manifest.export_kind,
            replay_package_ref=manifest.replay_package_ref,
            export_artifacts=manifest.export_artifacts,
            safety_scan_id=manifest.safety_scan_id,
            review_handoff_ready=manifest.review_handoff_ready,
            review_handoff_package_artifact_id=(
                manifest.review_handoff_package_artifact_id
            ),
            export_fingerprint=self._policy.compute_export_fingerprint(manifest),
            metadata=manifest.metadata,
            not_authoritative=True,
            not_canonical_session_snapshot=True,
            canonical_state_mutated=False,
            creates_draft_action=False,
            creates_reviewed_action=False,
            creates_authoritative_action=False,
            db_written=False,
            table_loop_used=False,
            auto_approved=False,
            review_enqueued=False,
        )

    def validate_components(
        self,
        request: AiSandboxReplayExportBuildRequest,
        *,
        replay_frames: Sequence[AiSandboxReplayFrameRef] = (),
        timeline_index: AiSandboxReplayTimelineIndex | None = None,
        replay_package_ref: AiSandboxReplayPackageRef | None = None,
        export_package_manifest: AiSandboxExportPackageManifest | None = None,
    ) -> AiSandboxReplayExportBuildValidationResult:
        errors: list[AiSandboxReplayExportBuildViolation] = []
        _validate_request(request, errors)
        _validate_frames(request, replay_frames, errors)
        if timeline_index is not None:
            _validate_timeline_index(timeline_index, errors)
        if replay_package_ref is not None:
            _validate_replay_package(replay_package_ref, errors)
        if export_package_manifest is not None:
            _validate_export_manifest(export_package_manifest, errors)
        _validate_marker_fields(_request_marker_fields(request), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(request.metadata or {}),
        )

    def build(
        self,
        request: AiSandboxReplayExportBuildRequest,
    ) -> AiSandboxReplayExportBuildResult:
        preflight = self.validate_components(request)
        safe_metadata = dict(preflight.sanitized_metadata or {})
        if not preflight.is_valid:
            return AiSandboxReplayExportBuildResult(
                replay_frames=(),
                timeline_index=None,
                observer_replay_summary=None,
                replay_package_ref=None,
                export_package_manifest=None,
                validation_result=preflight,
                build_fingerprint=_build_fingerprint(
                    request=request,
                    replay_frames=(),
                    timeline_index=None,
                    observer_summary=None,
                    replay_package=None,
                    export_manifest=None,
                ),
                safe_metadata=safe_metadata,
            )

        replay_frames = self.build_replay_frames(request)
        timeline_index = self.build_timeline_index(
            replay_frames,
            run_id=request.run_id,
            stop_reason=request.source_state.stop_reason if request.source_state else None,
        )
        observer_summary = self.build_observer_summary(request, replay_frames)
        replay_package = self.build_replay_package(
            request,
            replay_frames,
            timeline_index,
            observer_summary,
        )
        export_manifest = self.build_export_manifest(request, replay_package)
        validation = self.validate_components(
            request,
            replay_frames=replay_frames,
            timeline_index=timeline_index,
            replay_package_ref=replay_package,
            export_package_manifest=export_manifest,
        )
        return AiSandboxReplayExportBuildResult(
            replay_frames=replay_frames,
            timeline_index=timeline_index,
            observer_replay_summary=observer_summary,
            replay_package_ref=replay_package,
            export_package_manifest=export_manifest,
            validation_result=validation,
            build_fingerprint=_build_fingerprint(
                request=request,
                replay_frames=replay_frames,
                timeline_index=timeline_index,
                observer_summary=observer_summary,
                replay_package=replay_package,
                export_manifest=export_manifest,
            ),
            safe_metadata=dict(validation.sanitized_metadata or {}),
        )


def _validate_request(
    request: AiSandboxReplayExportBuildRequest,
    errors: list[AiSandboxReplayExportBuildViolation],
) -> None:
    if not request.run_id:
        errors.append(_error(AiSandboxReplayExportBuildViolationCode.MISSING_RUN_ID, "run_id is required.", "run_id"))
    if not request.source_manifest_id:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.MISSING_SOURCE_MANIFEST_ID,
                "source_manifest_id is required.",
                "source_manifest_id",
            )
        )
    if not request.source_history_entry_id:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.MISSING_SOURCE_HISTORY_ENTRY_ID,
                "source_history_entry_id is required.",
                "source_history_entry_id",
            )
        )
    if request.source_state is None:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.MISSING_SOURCE_STATE,
                "source_state is required.",
                "source_state",
            )
        )
    else:
        if not request.source_state.not_authoritative:
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.SOURCE_STATE_NOT_AUTHORITATIVE_REQUIRED,
                    "source_state must remain not_authoritative=True.",
                    "source_state.not_authoritative",
                )
            )
        if request.source_state.canonical_state_mutated:
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.SOURCE_STATE_CANONICAL_MUTATION_REJECTED,
                    "source_state cannot mutate canonical state.",
                    "source_state.canonical_state_mutated",
                )
            )
    if not request.not_authoritative:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.REQUEST_NOT_AUTHORITATIVE_REQUIRED,
                "Build request must remain not_authoritative=True.",
                "not_authoritative",
            )
        )
    if request.canonical_state_mutated:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.REQUEST_CANONICAL_MUTATION_REJECTED,
                "Build request cannot mutate canonical state.",
                "canonical_state_mutated",
            )
        )
    if request.review_handoff_ready and not request.review_handoff_package_artifact_id:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.HANDOFF_ARTIFACT_REQUIRED,
                "Handoff-ready export requires handoff package artifact id.",
                "review_handoff_package_artifact_id",
            )
        )


def _validate_frames(
    request: AiSandboxReplayExportBuildRequest,
    frames: Sequence[AiSandboxReplayFrameRef],
    errors: list[AiSandboxReplayExportBuildViolation],
) -> None:
    seen: set[str] = set()
    for frame in frames:
        if frame.frame_id in seen:
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.DUPLICATE_REPLAY_FRAME_ID,
                    "Replay frame ids must be unique.",
                    "replay_frames",
                )
            )
        seen.add(frame.frame_id)
        if frame.run_id != request.run_id:
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.REPLAY_FRAME_RUN_ID_MISMATCH,
                    "Replay frame run_id must match request run_id.",
                    f"replay_frames.{frame.frame_id}.run_id",
                )
            )
        if not frame.not_authoritative:
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.REPLAY_FRAME_NOT_AUTHORITATIVE_REQUIRED,
                    "Replay frames must remain not_authoritative=True.",
                    f"replay_frames.{frame.frame_id}.not_authoritative",
                )
            )
        if frame.canonical_state_mutated:
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.REPLAY_FRAME_CANONICAL_MUTATION_REJECTED,
                    "Replay frames cannot mutate canonical state.",
                    f"replay_frames.{frame.frame_id}.canonical_state_mutated",
                )
            )


def _validate_timeline_index(
    index: AiSandboxReplayTimelineIndex,
    errors: list[AiSandboxReplayExportBuildViolation],
) -> None:
    seen: set[str] = set()
    for frame_id in index.frame_ids:
        if frame_id in seen:
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.DUPLICATE_TIMELINE_FRAME_ID,
                    "Timeline index frame ids must be unique.",
                    "timeline_index.frame_ids",
                )
            )
        seen.add(frame_id)


def _validate_replay_package(
    package: AiSandboxReplayPackageRef,
    errors: list[AiSandboxReplayExportBuildViolation],
) -> None:
    if not package.not_authoritative:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.REPLAY_PACKAGE_NOT_AUTHORITATIVE_REQUIRED,
                "Replay package must remain not_authoritative=True.",
                "replay_package_ref.not_authoritative",
            )
        )
    if not package.not_canonical_session_snapshot:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.REPLAY_PACKAGE_CANONICAL_SNAPSHOT_REJECTED,
                "Replay package is not a canonical session snapshot.",
                "replay_package_ref.not_canonical_session_snapshot",
            )
        )
    if package.canonical_state_mutated:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.REPLAY_PACKAGE_CANONICAL_MUTATION_REJECTED,
                "Replay package cannot mutate canonical state.",
                "replay_package_ref.canonical_state_mutated",
            )
        )


def _validate_export_manifest(
    manifest: AiSandboxExportPackageManifest,
    errors: list[AiSandboxReplayExportBuildViolation],
) -> None:
    checks = (
        (
            not manifest.not_authoritative,
            AiSandboxReplayExportBuildViolationCode.EXPORT_MANIFEST_NOT_AUTHORITATIVE_REQUIRED,
            "Export manifest must remain not_authoritative=True.",
            "export_package_manifest.not_authoritative",
        ),
        (
            not manifest.not_canonical_session_snapshot,
            AiSandboxReplayExportBuildViolationCode.EXPORT_MANIFEST_CANONICAL_SNAPSHOT_REJECTED,
            "Export manifest is not a canonical session snapshot.",
            "export_package_manifest.not_canonical_session_snapshot",
        ),
        (
            manifest.canonical_state_mutated,
            AiSandboxReplayExportBuildViolationCode.EXPORT_MANIFEST_CANONICAL_MUTATION_REJECTED,
            "Export manifest cannot mutate canonical state.",
            "export_package_manifest.canonical_state_mutated",
        ),
        (
            manifest.creates_draft_action,
            AiSandboxReplayExportBuildViolationCode.DRAFT_ACTION_CREATION_REJECTED,
            "Export manifest cannot create DraftAction.",
            "export_package_manifest.creates_draft_action",
        ),
        (
            manifest.creates_reviewed_action,
            AiSandboxReplayExportBuildViolationCode.REVIEWED_ACTION_CREATION_REJECTED,
            "Export manifest cannot create ReviewedAction.",
            "export_package_manifest.creates_reviewed_action",
        ),
        (
            manifest.creates_authoritative_action,
            AiSandboxReplayExportBuildViolationCode.AUTHORITATIVE_ACTION_CREATION_REJECTED,
            "Export manifest cannot create authoritative action.",
            "export_package_manifest.creates_authoritative_action",
        ),
        (
            manifest.db_written,
            AiSandboxReplayExportBuildViolationCode.DB_WRITE_REJECTED,
            "Export manifest cannot represent DB writes.",
            "export_package_manifest.db_written",
        ),
        (
            manifest.table_loop_used,
            AiSandboxReplayExportBuildViolationCode.TABLE_LOOP_REJECTED,
            "Export manifest cannot represent table-loop usage.",
            "export_package_manifest.table_loop_used",
        ),
        (
            manifest.auto_approved,
            AiSandboxReplayExportBuildViolationCode.AUTO_APPROVE_REJECTED,
            "Export manifest cannot represent auto approval.",
            "export_package_manifest.auto_approved",
        ),
        (
            manifest.review_enqueued,
            AiSandboxReplayExportBuildViolationCode.REVIEW_ENQUEUE_REJECTED,
            "Export manifest cannot enqueue review.",
            "export_package_manifest.review_enqueued",
        ),
    )
    for failed, code, message, field in checks:
        if failed:
            errors.append(_error(code, message, field))
    if manifest.review_handoff_ready and not manifest.review_handoff_package_artifact_id:
        errors.append(
            _error(
                AiSandboxReplayExportBuildViolationCode.HANDOFF_ARTIFACT_REQUIRED,
                "Handoff-ready export requires handoff package artifact id.",
                "export_package_manifest.review_handoff_package_artifact_id",
            )
        )


def _request_marker_fields(
    request: AiSandboxReplayExportBuildRequest,
) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("run_id", request.run_id),
        ("source_manifest_id", request.source_manifest_id),
        ("source_history_entry_id", request.source_history_entry_id),
        (
            "review_handoff_package_artifact_id",
            request.review_handoff_package_artifact_id or "",
        ),
        *_metadata_fields("metadata", request.metadata or {}),
    ]
    if request.source_state is not None:
        fields.extend(_source_state_marker_fields(request.source_state))
    for checkpoint in request.pause_checkpoint_refs:
        fields.extend(_pause_checkpoint_marker_fields(checkpoint))
    return tuple(fields)


def _source_state_marker_fields(
    source_state: AiSandboxReplayExportSourceState,
) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("source_state.run_id", source_state.run_id),
        ("source_state.stop_reason", source_state.stop_reason or ""),
        *_metadata_fields("source_state.metadata", source_state.metadata or {}),
    ]
    for event in source_state.timeline_event_refs:
        fields.extend(
            (
                ("timeline_event.event_id", event.event_id),
                ("timeline_event.actor_id", event.actor_id or ""),
                *_metadata_fields("timeline_event.metadata", event.metadata or {}),
            )
        )
    for memory in source_state.memory_entry_refs:
        fields.extend(
            (
                ("memory_entry.memory_id", memory.memory_id),
                *_metadata_fields("memory_entry.metadata", memory.metadata or {}),
            )
        )
    if source_state.observer_report_snapshot_ref is not None:
        observer = source_state.observer_report_snapshot_ref
        fields.extend(
            (
                ("observer_report_snapshot_ref.observer_report_id", observer.observer_report_id),
                *_metadata_fields("observer_report_snapshot_ref.metadata", observer.metadata or {}),
            )
        )
    return tuple(fields)


def _pause_checkpoint_marker_fields(
    checkpoint: AiSandboxReplayExportPauseCheckpointRef,
) -> tuple[tuple[str, str], ...]:
    return (
        ("pause_checkpoint.checkpoint_id", checkpoint.checkpoint_id),
        *_metadata_fields("pause_checkpoint.metadata", checkpoint.metadata or {}),
    )


def _validate_marker_fields(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxReplayExportBuildViolation],
) -> None:
    for field, value in fields:
        lowered = value.casefold()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.RAW_MARKER_REJECTED,
                    "Raw context/provider/model/session markers are forbidden.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.SECRET_MARKER_REJECTED,
                    "Private or secret markers are forbidden.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Authoritative action markers are forbidden.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
                    "Review enqueue, approve, or table-loop markers are forbidden.",
                    field,
                )
            )
        if _contains_production_marker(lowered):
            errors.append(
                _error(
                    AiSandboxReplayExportBuildViolationCode.PRODUCTION_MARKER_REJECTED,
                    "Production/autonomous wording markers are forbidden.",
                    field,
                )
            )


def _build_fingerprint(
    *,
    request: AiSandboxReplayExportBuildRequest,
    replay_frames: Sequence[AiSandboxReplayFrameRef],
    timeline_index: AiSandboxReplayTimelineIndex | None,
    observer_summary: AiSandboxObserverReplaySummary | None,
    replay_package: AiSandboxReplayPackageRef | None,
    export_manifest: AiSandboxExportPackageManifest | None,
) -> str:
    return stable_fingerprint(
        {
            "request": request.to_payload(),
            "replay_frames": [frame.to_payload() for frame in replay_frames],
            "timeline_index": timeline_index.to_payload() if timeline_index else None,
            "observer_summary": (
                observer_summary.to_payload() if observer_summary else None
            ),
            "replay_package": replay_package.to_payload() if replay_package else None,
            "export_manifest": export_manifest.to_payload() if export_manifest else None,
        }
    )


def _frame_id(run_id: str, index: int, event_id: str) -> str:
    return f"replay-frame-{run_id}-{index:04d}-{event_id}"


def _last_round_index(frames: Sequence[AiSandboxReplayFrameRef]) -> int:
    if not frames:
        return 0
    return max(frame.round_index for frame in frames)


def _stable_actor_order(frames: Sequence[AiSandboxReplayFrameRef]) -> tuple[str, ...]:
    actor_order: list[str] = []
    seen: set[str] = set()
    for frame in frames:
        if frame.actor_id and frame.actor_id not in seen:
            actor_order.append(frame.actor_id)
            seen.add(frame.actor_id)
    return tuple(actor_order)


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> list[tuple[str, str]]:
    return [(f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items()]


def _validation_result(
    errors: Sequence[AiSandboxReplayExportBuildViolation],
    *,
    sanitized_metadata: Mapping[str, str],
) -> AiSandboxReplayExportBuildValidationResult:
    return AiSandboxReplayExportBuildValidationResult(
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
            "raw provider body",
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
            "canonical mutation",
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


def _error(
    code: AiSandboxReplayExportBuildViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxReplayExportBuildViolation:
    return AiSandboxReplayExportBuildViolation(
        code=code,
        message=message,
        field=field,
    )
