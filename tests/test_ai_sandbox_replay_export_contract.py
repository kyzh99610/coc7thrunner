from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from coc_runner.application.ai_sandbox_replay_export_contract import (
    AiSandboxExportArtifactRef,
    AiSandboxExportPackageManifest,
    AiSandboxReplayExportKind,
    AiSandboxReplayExportPolicy,
    AiSandboxReplayExportViolationCode,
    AiSandboxReplayFrameKind,
    AiSandboxReplayFrameRef,
    AiSandboxReplayPackageRef,
)


POLICY = AiSandboxReplayExportPolicy()


def test_valid_replay_package_validates() -> None:
    result = POLICY.validate_replay_package(_replay_package())

    assert result.is_valid


def test_valid_export_package_validates() -> None:
    result = POLICY.validate_export_manifest(_export_manifest())

    assert result.is_valid


def test_handoff_ready_export_validates_only_with_handoff_artifact_id() -> None:
    manifest = _export_manifest(
        export_kind=AiSandboxReplayExportKind.HANDOFF_READY_EXPORT,
        review_handoff_ready=True,
        review_handoff_package_artifact_id="handoff-artifact",
    )

    result = POLICY.validate_export_manifest(manifest)

    assert result.is_valid


def test_rejects_missing_replay_package_id() -> None:
    assert _has_code(
        POLICY.validate_replay_package(replace(_replay_package(), replay_package_id="")),
        AiSandboxReplayExportViolationCode.MISSING_REPLAY_PACKAGE_ID,
    )


def test_rejects_missing_run_id() -> None:
    assert _has_code(
        POLICY.validate_replay_package(replace(_replay_package(), run_id="")),
        AiSandboxReplayExportViolationCode.MISSING_RUN_ID,
    )


def test_rejects_missing_manifest_id() -> None:
    assert _has_code(
        POLICY.validate_replay_package(replace(_replay_package(), manifest_id="")),
        AiSandboxReplayExportViolationCode.MISSING_MANIFEST_ID,
    )


def test_rejects_missing_history_entry_id() -> None:
    assert _has_code(
        POLICY.validate_replay_package(replace(_replay_package(), history_entry_id="")),
        AiSandboxReplayExportViolationCode.MISSING_HISTORY_ENTRY_ID,
    )


def test_rejects_missing_timeline_index_id() -> None:
    assert _has_code(
        POLICY.validate_replay_package(replace(_replay_package(), timeline_index_id="")),
        AiSandboxReplayExportViolationCode.MISSING_TIMELINE_INDEX_ID,
    )


def test_rejects_replay_package_canonical_session_snapshot() -> None:
    assert _has_code(
        POLICY.validate_replay_package(
            replace(_replay_package(), not_canonical_session_snapshot=False)
        ),
        AiSandboxReplayExportViolationCode.CANONICAL_SESSION_SNAPSHOT_REJECTED,
    )


def test_rejects_replay_package_not_authoritative_false() -> None:
    assert _has_code(
        POLICY.validate_replay_package(replace(_replay_package(), not_authoritative=False)),
        AiSandboxReplayExportViolationCode.NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_replay_package_canonical_state_mutated_true() -> None:
    assert _has_code(
        POLICY.validate_replay_package(replace(_replay_package(), canonical_state_mutated=True)),
        AiSandboxReplayExportViolationCode.CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_duplicate_replay_frame_ids() -> None:
    frame = _frame("frame-1")
    package = _replay_package(frames=(frame, frame))

    assert _has_code(
        POLICY.validate_replay_package(package),
        AiSandboxReplayExportViolationCode.DUPLICATE_REPLAY_FRAME_ID,
    )


def test_rejects_replay_frame_run_id_mismatch() -> None:
    package = _replay_package(frames=(replace(_frame("frame-1"), run_id="other-run"),))

    assert _has_code(
        POLICY.validate_replay_package(package),
        AiSandboxReplayExportViolationCode.REPLAY_FRAME_RUN_ID_MISMATCH,
    )


def test_rejects_replay_frame_not_authoritative_false() -> None:
    package = _replay_package(frames=(replace(_frame("frame-1"), not_authoritative=False),))

    assert _has_code(
        POLICY.validate_replay_package(package),
        AiSandboxReplayExportViolationCode.REPLAY_FRAME_NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_replay_frame_canonical_state_mutated_true() -> None:
    package = _replay_package(frames=(replace(_frame("frame-1"), canonical_state_mutated=True),))

    assert _has_code(
        POLICY.validate_replay_package(package),
        AiSandboxReplayExportViolationCode.REPLAY_FRAME_CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_duplicate_timeline_index_frame_ids() -> None:
    index = POLICY.build_timeline_index((_frame("frame-1"), _frame("frame-1")))

    assert _has_code(
        POLICY.validate_timeline_index(index),
        AiSandboxReplayExportViolationCode.DUPLICATE_TIMELINE_FRAME_ID,
    )


def test_rejects_canonical_timeline_index() -> None:
    index = replace(POLICY.build_timeline_index(_frames()), not_canonical_timeline=False)

    assert _has_code(
        POLICY.validate_timeline_index(index),
        AiSandboxReplayExportViolationCode.CANONICAL_TIMELINE_REJECTED,
    )


def test_rejects_missing_export_package_id() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), export_package_id="")),
        AiSandboxReplayExportViolationCode.MISSING_EXPORT_PACKAGE_ID,
    )


def test_rejects_missing_source_manifest_id() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), source_manifest_id="")),
        AiSandboxReplayExportViolationCode.MISSING_SOURCE_MANIFEST_ID,
    )


def test_rejects_missing_source_history_entry_id() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), source_history_entry_id="")),
        AiSandboxReplayExportViolationCode.MISSING_SOURCE_HISTORY_ENTRY_ID,
    )


def test_rejects_missing_export_kind() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), export_kind=None)),
        AiSandboxReplayExportViolationCode.MISSING_EXPORT_KIND,
    )


def test_rejects_duplicate_export_artifact_ids() -> None:
    artifact = _artifact("export-json")
    manifest = _export_manifest(export_artifacts=(artifact, artifact))

    assert _has_code(
        POLICY.validate_export_manifest(manifest),
        AiSandboxReplayExportViolationCode.DUPLICATE_EXPORT_ARTIFACT_ID,
    )


def test_rejects_output_path_traversal() -> None:
    artifact = replace(_artifact("export-json"), path="../escape.json")
    manifest = _export_manifest(export_artifacts=(artifact,))

    assert _has_code(
        POLICY.validate_export_manifest(manifest),
        AiSandboxReplayExportViolationCode.INVALID_EXPORT_ARTIFACT_PATH,
    )


def test_rejects_data_coc_runner_db_path() -> None:
    artifact = replace(_artifact("export-json"), path="data/coc_runner.db")
    manifest = _export_manifest(export_artifacts=(artifact,))

    assert _has_code(
        POLICY.validate_export_manifest(manifest),
        AiSandboxReplayExportViolationCode.PRODUCTION_DB_PATH_REJECTED,
    )


def test_rejects_export_manifest_not_authoritative_false() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), not_authoritative=False)),
        AiSandboxReplayExportViolationCode.NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_export_canonical_session_snapshot() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(
            replace(_export_manifest(), not_canonical_session_snapshot=False)
        ),
        AiSandboxReplayExportViolationCode.CANONICAL_SESSION_SNAPSHOT_REJECTED,
    )


def test_rejects_export_canonical_state_mutated_true() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), canonical_state_mutated=True)),
        AiSandboxReplayExportViolationCode.CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_creates_draft_action_true() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), creates_draft_action=True)),
        AiSandboxReplayExportViolationCode.DRAFT_ACTION_CREATION_REJECTED,
    )


def test_rejects_creates_reviewed_action_true() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), creates_reviewed_action=True)),
        AiSandboxReplayExportViolationCode.REVIEWED_ACTION_CREATION_REJECTED,
    )


def test_rejects_creates_authoritative_action_true() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(
            replace(_export_manifest(), creates_authoritative_action=True)
        ),
        AiSandboxReplayExportViolationCode.AUTHORITATIVE_ACTION_CREATION_REJECTED,
    )


def test_rejects_db_written_true() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), db_written=True)),
        AiSandboxReplayExportViolationCode.DB_WRITE_REJECTED,
    )


def test_rejects_table_loop_used_true() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), table_loop_used=True)),
        AiSandboxReplayExportViolationCode.TABLE_LOOP_REJECTED,
    )


def test_rejects_auto_approved_true() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), auto_approved=True)),
        AiSandboxReplayExportViolationCode.AUTO_APPROVE_REJECTED,
    )


def test_rejects_review_enqueued_true() -> None:
    assert _has_code(
        POLICY.validate_export_manifest(replace(_export_manifest(), review_enqueued=True)),
        AiSandboxReplayExportViolationCode.REVIEW_ENQUEUE_REJECTED,
    )


def test_rejects_handoff_ready_without_handoff_artifact_id() -> None:
    manifest = _export_manifest(review_handoff_ready=True, review_handoff_package_artifact_id=None)

    assert _has_code(
        POLICY.validate_export_manifest(manifest),
        AiSandboxReplayExportViolationCode.HANDOFF_ARTIFACT_REQUIRED,
    )


def test_rejects_raw_context_marker() -> None:
    _assert_marker_rejected("raw_context", AiSandboxReplayExportViolationCode.RAW_MARKER_REJECTED)


def test_rejects_raw_provider_envelope_marker() -> None:
    _assert_marker_rejected(
        "raw_provider_envelope",
        AiSandboxReplayExportViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_raw_model_output_marker() -> None:
    _assert_marker_rejected(
        "raw_model_output",
        AiSandboxReplayExportViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_session_json_marker() -> None:
    _assert_marker_rejected("session_json", AiSandboxReplayExportViolationCode.RAW_MARKER_REJECTED)


def test_rejects_private_notes_marker() -> None:
    _assert_marker_rejected(
        "private_notes",
        AiSandboxReplayExportViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_secret_state_refs_marker() -> None:
    _assert_marker_rejected(
        "secret_state_refs",
        AiSandboxReplayExportViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_ai_player_secret_marker() -> None:
    _assert_marker_rejected(
        "AI_PLAYER_SECRET_MARKER",
        AiSandboxReplayExportViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_authoritative_apply_marker() -> None:
    _assert_marker_rejected(
        "authoritative_apply",
        AiSandboxReplayExportViolationCode.AUTHORITATIVE_MARKER_REJECTED,
    )


def test_rejects_enqueue_review_marker() -> None:
    _assert_marker_rejected(
        "enqueue_review",
        AiSandboxReplayExportViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_approve_action_marker() -> None:
    _assert_marker_rejected(
        "approve_action",
        AiSandboxReplayExportViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_table_loop_marker() -> None:
    _assert_marker_rejected(
        "table_loop",
        AiSandboxReplayExportViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_production_ai_enabled_marker() -> None:
    _assert_marker_rejected(
        "production AI enabled",
        AiSandboxReplayExportViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_rejects_autonomous_canonical_marker() -> None:
    _assert_marker_rejected(
        "autonomous canonical",
        AiSandboxReplayExportViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_rejects_canonical_progression_marker() -> None:
    _assert_marker_rejected(
        "canonical progression",
        AiSandboxReplayExportViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_export_fingerprint_deterministic() -> None:
    manifest = _export_manifest()

    assert POLICY.compute_export_fingerprint(manifest) == POLICY.compute_export_fingerprint(manifest)


def test_changing_export_artifact_changes_fingerprint() -> None:
    left = _export_manifest()
    right = _export_manifest(
        export_artifacts=(replace(_artifact("export-json"), content_fingerprint="fp-changed"),)
    )

    assert POLICY.compute_export_fingerprint(left) != POLICY.compute_export_fingerprint(right)


def test_timeline_index_builder_deterministic() -> None:
    frames = _frames()

    left = POLICY.build_timeline_index(frames)
    right = POLICY.build_timeline_index(frames)

    assert left.index_fingerprint == right.index_fingerprint


def test_dependency_boundary_has_no_forbidden_imports() -> None:
    source = Path("src/coc_runner/application/ai_sandbox_replay_export_contract.py").read_text(
        encoding="utf-8"
    )
    import_lines = [
        line.casefold()
        for line in source.splitlines()
        if line.startswith("import ") or line.startswith("from ")
    ]

    forbidden_import_markers = (
        "provider",
        "shim",
        "model",
        "api",
        "table_loop",
        "db",
        "database",
        "review",
        "approve",
    )
    assert not any(
        marker in line
        for line in import_lines
        for marker in forbidden_import_markers
    )


def _frame(
    frame_id: str,
    *,
    actor_id: str | None = "keeper",
    frame_kind: AiSandboxReplayFrameKind = AiSandboxReplayFrameKind.TIMELINE_EVENT,
) -> AiSandboxReplayFrameRef:
    return AiSandboxReplayFrameRef.build(
        frame_id=frame_id,
        frame_kind=frame_kind,
        run_id="run-001",
        round_index=1,
        actor_id=actor_id,
        source_event_id=f"event-{frame_id}",
        summary_fingerprint=f"fp-summary-{frame_id}",
        state_fingerprint=f"fp-state-{frame_id}",
        metadata={"frame": "fingerprint_only"},
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _frames() -> tuple[AiSandboxReplayFrameRef, ...]:
    return (
        _frame("frame-1", actor_id="keeper"),
        _frame("frame-2", actor_id="investigator-1"),
        _frame("frame-3", actor_id="investigator-2"),
    )


def _replay_package(
    *,
    frames: tuple[AiSandboxReplayFrameRef, ...] | None = None,
    metadata: dict[str, str] | None = None,
) -> AiSandboxReplayPackageRef:
    replay_frames = frames if frames is not None else _frames()
    return AiSandboxReplayPackageRef.build(
        replay_package_id="replay-package-001",
        run_id="run-001",
        manifest_id="manifest-run-001",
        history_entry_id="history-run-001",
        timeline_index_id="timeline-index-run-001",
        observer_summary_id="observer-summary-001",
        pause_checkpoint_ids=("checkpoint-001",),
        replay_artifact_id="replay-artifact-001",
        package_fingerprint="fp-replay-package",
        frames=replay_frames,
        metadata=metadata or {"replay": "artifact_only"},
        not_canonical_session_snapshot=True,
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _artifact(export_artifact_id: str) -> AiSandboxExportArtifactRef:
    return AiSandboxExportArtifactRef.build(
        export_artifact_id=export_artifact_id,
        kind=AiSandboxReplayExportKind.EXPORT_PACKAGE,
        path=f"build-artifacts/local-model-baseline/phase20d/{export_artifact_id}.json",
        path_fingerprint=f"fp-path-{export_artifact_id}",
        content_fingerprint=f"fp-content-{export_artifact_id}",
        byte_size=256,
        safe_to_share=True,
        metadata={"artifact": "fingerprint_only"},
    )


def _export_manifest(
    *,
    export_kind: AiSandboxReplayExportKind | None = AiSandboxReplayExportKind.EXPORT_PACKAGE,
    export_artifacts: tuple[AiSandboxExportArtifactRef, ...] | None = None,
    review_handoff_ready: bool = False,
    review_handoff_package_artifact_id: str | None = None,
    metadata: dict[str, str] | None = None,
) -> AiSandboxExportPackageManifest:
    return AiSandboxExportPackageManifest.build(
        export_package_id="export-package-001",
        run_id="run-001",
        source_manifest_id="manifest-run-001",
        source_history_entry_id="history-run-001",
        export_kind=export_kind,
        replay_package_ref=_replay_package(),
        export_artifacts=export_artifacts if export_artifacts is not None else (_artifact("export-json"),),
        safety_scan_id="safety-scan-001",
        review_handoff_ready=review_handoff_ready,
        review_handoff_package_artifact_id=review_handoff_package_artifact_id,
        export_fingerprint="fp-export-package",
        metadata=metadata or {"export": "sandbox_only"},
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


def _assert_marker_rejected(
    marker: str,
    expected_code: AiSandboxReplayExportViolationCode,
) -> None:
    manifest = _export_manifest(metadata={"marker": marker})

    assert _has_code(POLICY.validate_export_manifest(manifest), expected_code)


def _has_code(result: object, code: AiSandboxReplayExportViolationCode) -> bool:
    violations = getattr(result, "violations")
    return any(violation.code == code for violation in violations)
