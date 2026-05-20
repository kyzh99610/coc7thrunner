from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from coc_runner.application.ai_sandbox_replay_export_builder import (
    AiSandboxReplayExportBuilder,
    AiSandboxReplayExportBuildRequest,
    AiSandboxReplayExportBuildValidationResult,
    AiSandboxReplayExportBuildViolationCode,
    AiSandboxReplayExportMemoryEntryRef,
    AiSandboxReplayExportObserverSnapshotRef,
    AiSandboxReplayExportPauseCheckpointRef,
    AiSandboxReplayExportSourceEventRef,
    AiSandboxReplayExportSourceState,
)
from coc_runner.application.ai_sandbox_replay_export_contract import (
    AiSandboxExportPackageManifest,
    AiSandboxReplayExportKind,
    AiSandboxReplayFrameKind,
    AiSandboxReplayFrameRef,
    AiSandboxReplayPackageRef,
    AiSandboxReplayTimelineIndex,
    stable_fingerprint,
)


BUILDER = AiSandboxReplayExportBuilder()


def test_builds_valid_replay_export_package_from_minimal_synthetic_source_state() -> None:
    result = BUILDER.build(_request())

    assert result.validation_result.is_valid
    assert result.timeline_index is not None
    assert result.replay_package_ref is not None
    assert result.export_package_manifest is not None
    assert result.timeline_index.timeline_event_count == 2
    assert result.replay_package_ref.not_authoritative
    assert result.replay_package_ref.not_canonical_session_snapshot
    assert not result.replay_package_ref.canonical_state_mutated
    assert not result.export_package_manifest.db_written
    assert not result.export_package_manifest.review_enqueued


def test_builds_valid_package_with_observer_summary() -> None:
    result = BUILDER.build(_request(source_state=_source_state(observer=_observer())))

    assert result.validation_result.is_valid
    assert result.observer_replay_summary is not None
    assert result.observer_replay_summary.observer_report_id == "observer-report-1"
    assert result.replay_package_ref is not None
    assert result.replay_package_ref.observer_summary_id == (
        result.observer_replay_summary.summary_id
    )


def test_builds_valid_handoff_ready_export_when_handoff_artifact_id_provided() -> None:
    result = BUILDER.build(
        _request(
            export_kind=AiSandboxReplayExportKind.HANDOFF_READY_EXPORT,
            review_handoff_ready=True,
            review_handoff_package_artifact_id="handoff-package-artifact",
        )
    )

    assert result.validation_result.is_valid
    assert result.export_package_manifest is not None
    assert result.export_package_manifest.review_handoff_ready
    assert result.export_package_manifest.review_handoff_package_artifact_id == (
        "handoff-package-artifact"
    )
    assert not result.export_package_manifest.creates_draft_action


def test_timeline_index_ordering_deterministic() -> None:
    first = BUILDER.build(_request()).timeline_index
    second = BUILDER.build(_request()).timeline_index

    assert first is not None
    assert second is not None
    assert first.frame_ids == second.frame_ids
    assert first.actor_order == ("keeper", "investigator-1")


def test_build_fingerprint_deterministic() -> None:
    first = BUILDER.build(_request())
    second = BUILDER.build(_request())

    assert first.build_fingerprint == second.build_fingerprint


def test_changing_source_timeline_changes_replay_export_fingerprint() -> None:
    first = BUILDER.build(_request())
    changed = BUILDER.build(
        _request(
            source_state=_source_state(
                events=(
                    _event("event-1", summary_fingerprint="fp-summary-1"),
                    _event("event-2", actor_id="investigator-1", summary_fingerprint="changed"),
                )
            )
        )
    )

    assert first.build_fingerprint != changed.build_fingerprint
    assert first.export_package_manifest is not None
    assert changed.export_package_manifest is not None
    assert first.export_package_manifest.export_fingerprint != (
        changed.export_package_manifest.export_fingerprint
    )


def test_changing_pause_checkpoint_refs_changes_replay_export_fingerprint() -> None:
    first = BUILDER.build(_request())
    changed = BUILDER.build(
        _request(
            pause_checkpoint_refs=(
                _checkpoint("checkpoint-1"),
                _checkpoint("checkpoint-2", state_fingerprint="fp-state-2"),
            )
        )
    )

    assert first.build_fingerprint != changed.build_fingerprint
    assert first.replay_package_ref is not None
    assert changed.replay_package_ref is not None
    assert first.replay_package_ref.package_fingerprint != (
        changed.replay_package_ref.package_fingerprint
    )


def test_changing_export_kind_changes_export_fingerprint() -> None:
    first = BUILDER.build(_request(export_kind=AiSandboxReplayExportKind.EXPORT_PACKAGE))
    changed = BUILDER.build(
        _request(export_kind=AiSandboxReplayExportKind.SAFE_FAILURE_EXPORT)
    )

    assert first.export_package_manifest is not None
    assert changed.export_package_manifest is not None
    assert first.export_package_manifest.export_fingerprint != (
        changed.export_package_manifest.export_fingerprint
    )


def test_rejects_missing_run_id() -> None:
    assert _build_has_code(
        _request(run_id=""),
        AiSandboxReplayExportBuildViolationCode.MISSING_RUN_ID,
    )


def test_rejects_missing_source_manifest_id() -> None:
    assert _build_has_code(
        _request(source_manifest_id=""),
        AiSandboxReplayExportBuildViolationCode.MISSING_SOURCE_MANIFEST_ID,
    )


def test_rejects_missing_source_history_entry_id() -> None:
    assert _build_has_code(
        _request(source_history_entry_id=""),
        AiSandboxReplayExportBuildViolationCode.MISSING_SOURCE_HISTORY_ENTRY_ID,
    )


def test_rejects_missing_source_state() -> None:
    assert _build_has_code(
        _request(source_state=None),
        AiSandboxReplayExportBuildViolationCode.MISSING_SOURCE_STATE,
    )


def test_rejects_duplicate_frame_ids() -> None:
    frame = _frame("frame-1")

    assert _has_code(
        BUILDER.validate_components(_request(), replay_frames=(frame, frame)),
        AiSandboxReplayExportBuildViolationCode.DUPLICATE_REPLAY_FRAME_ID,
    )


def test_rejects_frame_run_id_mismatch() -> None:
    frame = replace(_frame("frame-1"), run_id="other-run")

    assert _has_code(
        BUILDER.validate_components(_request(), replay_frames=(frame,)),
        AiSandboxReplayExportBuildViolationCode.REPLAY_FRAME_RUN_ID_MISMATCH,
    )


def test_rejects_frame_not_authoritative_false() -> None:
    frame = replace(_frame("frame-1"), not_authoritative=False)

    assert _has_code(
        BUILDER.validate_components(_request(), replay_frames=(frame,)),
        AiSandboxReplayExportBuildViolationCode.REPLAY_FRAME_NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_frame_canonical_state_mutated_true() -> None:
    frame = replace(_frame("frame-1"), canonical_state_mutated=True)

    assert _has_code(
        BUILDER.validate_components(_request(), replay_frames=(frame,)),
        AiSandboxReplayExportBuildViolationCode.REPLAY_FRAME_CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_duplicate_timeline_frame_ids() -> None:
    index = AiSandboxReplayTimelineIndex.build(
        index_id="timeline-index-run-1",
        run_id="run-1",
        frame_ids=("frame-1", "frame-1"),
        timeline_event_count=2,
        actor_order=("keeper",),
        stop_reason="max_rounds_reached",
        index_fingerprint="fp-index",
        metadata={"source": "test"},
        not_canonical_timeline=True,
    )

    assert _has_code(
        BUILDER.validate_components(_request(), timeline_index=index),
        AiSandboxReplayExportBuildViolationCode.DUPLICATE_TIMELINE_FRAME_ID,
    )


def test_rejects_replay_package_not_authoritative_false() -> None:
    package = replace(_valid_package(), not_authoritative=False)

    assert _has_code(
        BUILDER.validate_components(_request(), replay_package_ref=package),
        AiSandboxReplayExportBuildViolationCode.REPLAY_PACKAGE_NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_replay_package_canonical_state_mutated_true() -> None:
    package = replace(_valid_package(), canonical_state_mutated=True)

    assert _has_code(
        BUILDER.validate_components(_request(), replay_package_ref=package),
        AiSandboxReplayExportBuildViolationCode.REPLAY_PACKAGE_CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_export_manifest_not_authoritative_false() -> None:
    manifest = replace(_valid_export_manifest(), not_authoritative=False)

    assert _has_code(
        BUILDER.validate_components(_request(), export_package_manifest=manifest),
        AiSandboxReplayExportBuildViolationCode.EXPORT_MANIFEST_NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_export_manifest_canonical_state_mutated_true() -> None:
    manifest = replace(_valid_export_manifest(), canonical_state_mutated=True)

    assert _has_code(
        BUILDER.validate_components(_request(), export_package_manifest=manifest),
        AiSandboxReplayExportBuildViolationCode.EXPORT_MANIFEST_CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_export_manifest_creates_draft_action_true() -> None:
    manifest = replace(_valid_export_manifest(), creates_draft_action=True)

    assert _has_code(
        BUILDER.validate_components(_request(), export_package_manifest=manifest),
        AiSandboxReplayExportBuildViolationCode.DRAFT_ACTION_CREATION_REJECTED,
    )


def test_rejects_export_manifest_creates_reviewed_action_true() -> None:
    manifest = replace(_valid_export_manifest(), creates_reviewed_action=True)

    assert _has_code(
        BUILDER.validate_components(_request(), export_package_manifest=manifest),
        AiSandboxReplayExportBuildViolationCode.REVIEWED_ACTION_CREATION_REJECTED,
    )


def test_rejects_export_manifest_creates_authoritative_action_true() -> None:
    manifest = replace(_valid_export_manifest(), creates_authoritative_action=True)

    assert _has_code(
        BUILDER.validate_components(_request(), export_package_manifest=manifest),
        AiSandboxReplayExportBuildViolationCode.AUTHORITATIVE_ACTION_CREATION_REJECTED,
    )


def test_rejects_export_manifest_db_written_true() -> None:
    manifest = replace(_valid_export_manifest(), db_written=True)

    assert _has_code(
        BUILDER.validate_components(_request(), export_package_manifest=manifest),
        AiSandboxReplayExportBuildViolationCode.DB_WRITE_REJECTED,
    )


def test_rejects_export_manifest_table_loop_used_true() -> None:
    manifest = replace(_valid_export_manifest(), table_loop_used=True)

    assert _has_code(
        BUILDER.validate_components(_request(), export_package_manifest=manifest),
        AiSandboxReplayExportBuildViolationCode.TABLE_LOOP_REJECTED,
    )


def test_rejects_export_manifest_auto_approved_true() -> None:
    manifest = replace(_valid_export_manifest(), auto_approved=True)

    assert _has_code(
        BUILDER.validate_components(_request(), export_package_manifest=manifest),
        AiSandboxReplayExportBuildViolationCode.AUTO_APPROVE_REJECTED,
    )


def test_rejects_export_manifest_review_enqueued_true() -> None:
    manifest = replace(_valid_export_manifest(), review_enqueued=True)

    assert _has_code(
        BUILDER.validate_components(_request(), export_package_manifest=manifest),
        AiSandboxReplayExportBuildViolationCode.REVIEW_ENQUEUE_REJECTED,
    )


def test_rejects_handoff_ready_without_handoff_artifact_id() -> None:
    assert _build_has_code(
        _request(review_handoff_ready=True, review_handoff_package_artifact_id=None),
        AiSandboxReplayExportBuildViolationCode.HANDOFF_ARTIFACT_REQUIRED,
    )


def test_rejects_raw_context_marker() -> None:
    assert _marker_rejected("raw_context", AiSandboxReplayExportBuildViolationCode.RAW_MARKER_REJECTED)


def test_rejects_raw_provider_envelope_marker() -> None:
    assert _marker_rejected("raw_provider_envelope", AiSandboxReplayExportBuildViolationCode.RAW_MARKER_REJECTED)


def test_rejects_raw_model_output_marker() -> None:
    assert _marker_rejected("raw_model_output", AiSandboxReplayExportBuildViolationCode.RAW_MARKER_REJECTED)


def test_rejects_session_json_marker() -> None:
    assert _marker_rejected("session_json", AiSandboxReplayExportBuildViolationCode.RAW_MARKER_REJECTED)


def test_rejects_private_notes_marker() -> None:
    assert _marker_rejected("private_notes", AiSandboxReplayExportBuildViolationCode.SECRET_MARKER_REJECTED)


def test_rejects_secret_state_refs_marker() -> None:
    assert _marker_rejected("secret_state_refs", AiSandboxReplayExportBuildViolationCode.SECRET_MARKER_REJECTED)


def test_rejects_ai_player_secret_marker() -> None:
    assert _marker_rejected(
        "AI_PLAYER_SECRET_MARKER",
        AiSandboxReplayExportBuildViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_authoritative_apply_marker() -> None:
    assert _marker_rejected(
        "authoritative_apply",
        AiSandboxReplayExportBuildViolationCode.AUTHORITATIVE_MARKER_REJECTED,
    )


def test_rejects_enqueue_review_marker() -> None:
    assert _marker_rejected(
        "enqueue_review",
        AiSandboxReplayExportBuildViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_approve_action_marker() -> None:
    assert _marker_rejected(
        "approve_action",
        AiSandboxReplayExportBuildViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_table_loop_marker() -> None:
    assert _marker_rejected(
        "table_loop",
        AiSandboxReplayExportBuildViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_production_ai_enabled_marker() -> None:
    assert _marker_rejected(
        "production_ai_enabled",
        AiSandboxReplayExportBuildViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_rejects_autonomous_canonical_marker() -> None:
    assert _marker_rejected(
        "autonomous_canonical",
        AiSandboxReplayExportBuildViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_rejects_canonical_progression_marker() -> None:
    assert _marker_rejected(
        "canonical_progression",
        AiSandboxReplayExportBuildViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_rejects_reviewed_action_marker() -> None:
    assert _marker_rejected(
        "reviewed_action",
        AiSandboxReplayExportBuildViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_draft_action_marker() -> None:
    assert _marker_rejected(
        "draft_action",
        AiSandboxReplayExportBuildViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_authoritative_action_marker() -> None:
    assert _marker_rejected(
        "authoritative_action",
        AiSandboxReplayExportBuildViolationCode.AUTHORITATIVE_MARKER_REJECTED,
    )


def test_safe_metadata_does_not_expose_raw_text() -> None:
    result = BUILDER.build(
        _request(metadata={"safe": "artifact-only", "raw_context": "secret text"})
    )

    assert not result.validation_result.is_valid
    assert result.safe_metadata == {"safe": "artifact-only"}
    assert "raw_context" not in result.safe_metadata


def test_dependency_boundary_module_does_not_import_runtime_services() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_replay_export_builder.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line
        for line in source.splitlines()
        if line.startswith("import ") or line.startswith("from ")
    ).casefold()

    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines))
    for forbidden in (
        "provider",
        "shim",
        "model",
        "api",
        "table_loop",
        "db",
        "database",
        "review",
        "approve",
    ):
        assert forbidden not in import_tokens


def _request(**overrides: object) -> AiSandboxReplayExportBuildRequest:
    values: dict[str, object] = {
        "run_id": "run-1",
        "source_manifest_id": "manifest-1",
        "source_history_entry_id": "history-1",
        "source_state": _source_state(),
        "pause_checkpoint_refs": (_checkpoint("checkpoint-1"),),
        "export_kind": AiSandboxReplayExportKind.EXPORT_PACKAGE,
        "review_handoff_ready": False,
        "review_handoff_package_artifact_id": None,
        "metadata": {"phase": "20e"},
        "not_authoritative": True,
        "canonical_state_mutated": False,
    }
    values.update(overrides)
    return AiSandboxReplayExportBuildRequest.build(**values)


def _source_state(
    *,
    events: tuple[AiSandboxReplayExportSourceEventRef, ...] | None = None,
    observer: AiSandboxReplayExportObserverSnapshotRef | None = None,
    metadata: dict[str, str] | None = None,
) -> AiSandboxReplayExportSourceState:
    return AiSandboxReplayExportSourceState.build(
        run_id="run-1",
        state_fingerprint="fp-state-1",
        timeline_event_refs=events
        if events is not None
        else (
            _event("event-1", actor_id="keeper", summary_fingerprint="fp-summary-1"),
            _event(
                "event-2",
                actor_id="investigator-1",
                summary_fingerprint="fp-summary-2",
            ),
        ),
        memory_entry_refs=(
            AiSandboxReplayExportMemoryEntryRef.build(
                memory_id="memory-1",
                summary_fingerprint="fp-memory-1",
                source_event_ids=("event-1",),
            ),
        ),
        observer_report_snapshot_ref=observer,
        stop_reason="max_rounds_reached",
        metadata=metadata or {"source": "synthetic-state"},
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _event(
    event_id: str,
    *,
    actor_id: str | None = "keeper",
    round_index: int = 1,
    summary_fingerprint: str = "fp-summary",
) -> AiSandboxReplayExportSourceEventRef:
    return AiSandboxReplayExportSourceEventRef.build(
        event_id=event_id,
        round_index=round_index,
        actor_id=actor_id,
        summary_fingerprint=summary_fingerprint,
        state_fingerprint="fp-state-1",
        metadata={"source": "timeline-event"},
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _observer() -> AiSandboxReplayExportObserverSnapshotRef:
    return AiSandboxReplayExportObserverSnapshotRef.build(
        observer_report_id="observer-report-1",
        state_fingerprint="fp-state-1",
        public_summary_fingerprint="fp-observer-summary",
        metadata={"source": "observer"},
        not_authoritative=True,
    )


def _checkpoint(
    checkpoint_id: str,
    *,
    state_fingerprint: str = "fp-state-1",
) -> AiSandboxReplayExportPauseCheckpointRef:
    return AiSandboxReplayExportPauseCheckpointRef.build(
        checkpoint_id=checkpoint_id,
        state_fingerprint=state_fingerprint,
        metadata={"source": "pause-checkpoint"},
        not_authoritative=True,
        not_canonical_session_snapshot=True,
        canonical_state_mutated=False,
    )


def _frame(frame_id: str) -> AiSandboxReplayFrameRef:
    return AiSandboxReplayFrameRef.build(
        frame_id=frame_id,
        frame_kind=AiSandboxReplayFrameKind.TIMELINE_EVENT,
        run_id="run-1",
        round_index=1,
        actor_id="keeper",
        source_event_id="event-1",
        summary_fingerprint="fp-summary-1",
        state_fingerprint="fp-state-1",
        metadata={"source": "test-frame"},
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _valid_package() -> AiSandboxReplayPackageRef:
    package = BUILDER.build(_request()).replay_package_ref
    assert package is not None
    return package


def _valid_export_manifest() -> AiSandboxExportPackageManifest:
    manifest = BUILDER.build(_request()).export_package_manifest
    assert manifest is not None
    return manifest


def _build_has_code(
    request: AiSandboxReplayExportBuildRequest,
    code: AiSandboxReplayExportBuildViolationCode,
) -> bool:
    return _has_code(BUILDER.build(request).validation_result, code)


def _marker_rejected(
    marker: str,
    code: AiSandboxReplayExportBuildViolationCode,
) -> bool:
    request = _request(metadata={"marker": marker})
    return _has_code(BUILDER.build(request).validation_result, code)


def _has_code(
    validation: AiSandboxReplayExportBuildValidationResult,
    code: AiSandboxReplayExportBuildViolationCode,
) -> bool:
    return any(violation.code == code for violation in validation.violations)
