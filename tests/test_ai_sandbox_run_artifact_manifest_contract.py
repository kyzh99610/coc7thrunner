from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from coc_runner.application.ai_sandbox_run_artifact_manifest_contract import (
    AiSandboxArtifactManifestViolationCode,
    AiSandboxReplayExportRef,
    AiSandboxReportArtifactRef,
    AiSandboxReviewHandoffReadiness,
    AiSandboxRunArtifactKind,
    AiSandboxRunArtifactManifest,
    AiSandboxRunArtifactManifestPolicy,
    AiSandboxRunArtifactRef,
    AiSandboxRunHistoryEntry,
    AiSandboxRunSourceMode,
    AiSandboxSafetyScanSummary,
)


POLICY = AiSandboxRunArtifactManifestPolicy()


def test_valid_fake_full_auto_manifest_validates() -> None:
    manifest = _manifest(AiSandboxRunSourceMode.FAKE_FULL_AUTO)

    result = POLICY.validate_manifest(manifest)

    assert result.is_valid


def test_valid_provider_backed_mocked_manifest_validates() -> None:
    manifest = _manifest(AiSandboxRunSourceMode.PROVIDER_BACKED_ONE_ROUND_MOCKED)

    result = POLICY.validate_manifest(manifest)

    assert result.is_valid


def test_valid_provider_real_mode_fake_server_manifest_validates() -> None:
    manifest = _manifest(AiSandboxRunSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER)

    result = POLICY.validate_manifest(manifest)

    assert result.is_valid


def test_manual_provider_smoke_skipped_manifest_validates_with_skip_report() -> None:
    skip_artifact = AiSandboxRunArtifactRef.build(
        artifact_id="skip-report",
        kind=AiSandboxRunArtifactKind.SKIP_REPORT,
        path="build-artifacts/local-model-baseline/phase19i/provider-real-provider-manual-smoke-skip.md",
        path_fingerprint="fp-skip-path",
        content_fingerprint="fp-skip-content",
        safe_to_share=True,
        metadata={"reason": "preflight_not_satisfied"},
    )
    manifest = replace(
        _manifest(
            scenario_id=None,
            party_id=None,
            source_mode=AiSandboxRunSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED,
            artifact_refs=(skip_artifact,),
            safety_scan_summary=_scan(passed=False, artifact_ids=("skip-report",)),
            history_entry=_history(
                source_mode=AiSandboxRunSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED,
                scenario_id=None,
                party_id=None,
                actor_order=(),
                stop_reason="preflight_not_satisfied",
                run_summary_artifact_id="skip-report",
            ),
        ),
        report_ref=None,
    )

    result = POLICY.validate_manifest(manifest)

    assert result.is_valid


def test_rejects_missing_manifest_id() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), manifest_id="")),
        AiSandboxArtifactManifestViolationCode.MISSING_MANIFEST_ID,
    )


def test_rejects_missing_run_id() -> None:
    manifest = replace(_manifest(), run_id="", history_entry=replace(_history(), run_id=""))

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.MISSING_RUN_ID,
    )


def test_rejects_missing_source_mode() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), source_mode=None)),
        AiSandboxArtifactManifestViolationCode.MISSING_SOURCE_MODE,
    )


def test_rejects_missing_scenario_id_for_non_skip() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), scenario_id=None)),
        AiSandboxArtifactManifestViolationCode.MISSING_SCENARIO_ID,
    )


def test_rejects_missing_party_id_for_non_skip() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), party_id=None)),
        AiSandboxArtifactManifestViolationCode.MISSING_PARTY_ID,
    )


def test_rejects_no_artifact_refs_for_non_skip() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), artifact_refs=())),
        AiSandboxArtifactManifestViolationCode.MISSING_ARTIFACT_REFS,
    )


def test_rejects_duplicate_artifact_ids() -> None:
    artifact = _artifact("run-json", AiSandboxRunArtifactKind.RUN_JSON)
    manifest = _manifest(artifact_refs=(artifact, artifact))

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.DUPLICATE_ARTIFACT_ID,
    )


def test_rejects_output_path_traversal() -> None:
    manifest = _manifest(
        artifact_refs=(
            replace(_artifact("run-json", AiSandboxRunArtifactKind.RUN_JSON), path="../leak.json"),
        )
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.INVALID_ARTIFACT_PATH,
    )


def test_rejects_data_coc_runner_db_path() -> None:
    manifest = _manifest(
        artifact_refs=(
            replace(
                _artifact("run-json", AiSandboxRunArtifactKind.RUN_JSON),
                path="data/coc_runner.db",
            ),
        )
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.PRODUCTION_DB_PATH_REJECTED,
    )


def test_rejects_missing_artifact_kind() -> None:
    manifest = _manifest(
        artifact_refs=(
            replace(_artifact("run-json", AiSandboxRunArtifactKind.RUN_JSON), kind=None),
        )
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.MISSING_ARTIFACT_KIND,
    )


def test_rejects_missing_path_fingerprint() -> None:
    manifest = _manifest(
        artifact_refs=(
            replace(_artifact("run-json", AiSandboxRunArtifactKind.RUN_JSON), path_fingerprint=""),
        )
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.MISSING_PATH_FINGERPRINT,
    )


def test_rejects_report_ref_unknown_artifact_id() -> None:
    manifest = replace(
        _manifest(),
        report_ref=AiSandboxReportArtifactRef.build(
            report_id="report",
            report_fingerprint="fp-report",
            html_artifact_id="missing-html",
            markdown_artifact_id="preview-md",
            visual_smoke_artifact_ids=("visual-json",),
        ),
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.UNKNOWN_REPORT_ARTIFACT_ID,
    )


def test_rejects_visual_smoke_ref_unknown_artifact_id() -> None:
    manifest = replace(
        _manifest(),
        report_ref=AiSandboxReportArtifactRef.build(
            report_id="report",
            report_fingerprint="fp-report",
            html_artifact_id="html-report",
            markdown_artifact_id="preview-md",
            visual_smoke_artifact_ids=("missing-visual",),
        ),
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.UNKNOWN_VISUAL_SMOKE_ARTIFACT_ID,
    )


def test_rejects_missing_safety_scan_summary() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), safety_scan_summary=None)),
        AiSandboxArtifactManifestViolationCode.MISSING_SAFETY_SCAN_SUMMARY,
    )


def test_rejects_unsafe_scan_without_safe_failure_or_skip_mode() -> None:
    manifest = replace(_manifest(), safety_scan_summary=_scan(passed=False))

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.UNSAFE_SCAN_REJECTED,
    )


def test_requires_human_review_for_handoff() -> None:
    manifest = replace(
        _manifest(),
        review_handoff_readiness=replace(_handoff(), requires_human_review=False),
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.HUMAN_REVIEW_REQUIRED,
    )


def test_rejects_handoff_creates_draft_action() -> None:
    manifest = replace(
        _manifest(),
        review_handoff_readiness=replace(_handoff(), creates_draft_action=True),
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.DRAFT_ACTION_CREATION_REJECTED,
    )


def test_rejects_handoff_creates_reviewed_action() -> None:
    manifest = replace(
        _manifest(),
        review_handoff_readiness=replace(_handoff(), creates_reviewed_action=True),
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.REVIEWED_ACTION_CREATION_REJECTED,
    )


def test_rejects_handoff_creates_authoritative_action() -> None:
    manifest = replace(
        _manifest(),
        review_handoff_readiness=replace(_handoff(), creates_authoritative_action=True),
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.AUTHORITATIVE_ACTION_CREATION_REJECTED,
    )


def test_rejects_replay_export_canonical_session_snapshot() -> None:
    manifest = replace(
        _manifest(),
        replay_export_ref=replace(_replay(), not_canonical_session_snapshot=False),
    )

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.CANONICAL_REPLAY_REJECTED,
    )


def test_rejects_history_run_id_mismatch() -> None:
    manifest = replace(_manifest(), history_entry=replace(_history(), run_id="other-run"))

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.HISTORY_RUN_ID_MISMATCH,
    )


def test_rejects_history_not_authoritative_false() -> None:
    manifest = replace(_manifest(), history_entry=replace(_history(), not_authoritative=False))

    assert _has_code(
        POLICY.validate_manifest(manifest),
        AiSandboxArtifactManifestViolationCode.HISTORY_NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_manifest_not_authoritative_false() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), not_authoritative=False)),
        AiSandboxArtifactManifestViolationCode.MANIFEST_NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_canonical_state_mutated_true() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), canonical_state_mutated=True)),
        AiSandboxArtifactManifestViolationCode.CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_db_written_true() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), db_written=True)),
        AiSandboxArtifactManifestViolationCode.DB_WRITE_REJECTED,
    )


def test_rejects_process_manager_used_true() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), process_manager_used=True)),
        AiSandboxArtifactManifestViolationCode.PROCESS_MANAGER_REJECTED,
    )


def test_rejects_retry_used_true() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), retry_used=True)),
        AiSandboxArtifactManifestViolationCode.RETRY_REJECTED,
    )


def test_rejects_auto_approved_true() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), auto_approved=True)),
        AiSandboxArtifactManifestViolationCode.AUTO_APPROVE_REJECTED,
    )


def test_rejects_table_loop_used_true() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), table_loop_used=True)),
        AiSandboxArtifactManifestViolationCode.TABLE_LOOP_REJECTED,
    )


def test_rejects_review_enqueued_true() -> None:
    assert _has_code(
        POLICY.validate_manifest(replace(_manifest(), review_enqueued=True)),
        AiSandboxArtifactManifestViolationCode.REVIEW_ENQUEUE_REJECTED,
    )


def test_rejects_raw_context_marker() -> None:
    _assert_marker_rejected("raw_context", AiSandboxArtifactManifestViolationCode.RAW_MARKER_REJECTED)


def test_rejects_raw_provider_envelope_marker() -> None:
    _assert_marker_rejected(
        "raw_provider_envelope",
        AiSandboxArtifactManifestViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_raw_model_output_marker() -> None:
    _assert_marker_rejected(
        "raw_model_output",
        AiSandboxArtifactManifestViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_session_json_marker() -> None:
    _assert_marker_rejected("session_json", AiSandboxArtifactManifestViolationCode.RAW_MARKER_REJECTED)


def test_rejects_private_notes_marker() -> None:
    _assert_marker_rejected(
        "private_notes",
        AiSandboxArtifactManifestViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_secret_state_refs_marker() -> None:
    _assert_marker_rejected(
        "secret_state_refs",
        AiSandboxArtifactManifestViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_ai_player_secret_marker() -> None:
    _assert_marker_rejected(
        "AI_PLAYER_SECRET_MARKER",
        AiSandboxArtifactManifestViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_authoritative_apply_marker() -> None:
    _assert_marker_rejected(
        "authoritative_apply",
        AiSandboxArtifactManifestViolationCode.AUTHORITATIVE_MARKER_REJECTED,
    )


def test_rejects_enqueue_review_marker() -> None:
    _assert_marker_rejected(
        "enqueue_review",
        AiSandboxArtifactManifestViolationCode.TABLE_LOOP_REJECTED,
    )


def test_rejects_approve_action_marker() -> None:
    _assert_marker_rejected(
        "approve_action",
        AiSandboxArtifactManifestViolationCode.TABLE_LOOP_REJECTED,
    )


def test_rejects_table_loop_marker() -> None:
    _assert_marker_rejected("table_loop", AiSandboxArtifactManifestViolationCode.TABLE_LOOP_REJECTED)


def test_rejects_production_ai_enabled_marker() -> None:
    _assert_marker_rejected(
        "production AI enabled",
        AiSandboxArtifactManifestViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_rejects_autonomous_canonical_marker() -> None:
    _assert_marker_rejected(
        "autonomous canonical",
        AiSandboxArtifactManifestViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_rejects_canonical_progression_marker() -> None:
    _assert_marker_rejected(
        "canonical progression",
        AiSandboxArtifactManifestViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_history_index_validates() -> None:
    index = POLICY.build_history_index((_history(),))

    result = POLICY.validate_history_index(index)

    assert result.is_valid


def test_history_index_rejects_duplicate_entries() -> None:
    history = _history()
    index = POLICY.build_history_index((history, history))

    assert _has_code(
        POLICY.validate_history_index(index),
        AiSandboxArtifactManifestViolationCode.DUPLICATE_HISTORY_ENTRY_ID,
    )


def test_history_index_not_canonical_timeline() -> None:
    index = replace(POLICY.build_history_index((_history(),)), not_canonical_timeline=False)

    assert _has_code(
        POLICY.validate_history_index(index),
        AiSandboxArtifactManifestViolationCode.CANONICAL_TIMELINE_REJECTED,
    )


def test_manifest_fingerprint_deterministic() -> None:
    manifest = _manifest()

    assert POLICY.compute_manifest_fingerprint(manifest) == POLICY.compute_manifest_fingerprint(manifest)


def test_changing_artifact_ref_changes_manifest_fingerprint() -> None:
    manifest = _manifest()
    changed = _manifest(
        artifact_refs=(
            replace(_artifact("run-json", AiSandboxRunArtifactKind.RUN_JSON), content_fingerprint="fp-changed"),
            _artifact("preview-md", AiSandboxRunArtifactKind.MARKDOWN_PREVIEW),
            _artifact("summary-md", AiSandboxRunArtifactKind.RUN_SUMMARY),
            _artifact("html-report", AiSandboxRunArtifactKind.HTML_REPORT),
            _artifact("visual-json", AiSandboxRunArtifactKind.VISUAL_SMOKE_JSON),
        )
    )

    assert POLICY.compute_manifest_fingerprint(manifest) != POLICY.compute_manifest_fingerprint(changed)


def test_dependency_boundary_has_no_forbidden_imports() -> None:
    source = Path("src/coc_runner/application/ai_sandbox_run_artifact_manifest_contract.py").read_text(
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


def _manifest(
    source_mode: AiSandboxRunSourceMode = AiSandboxRunSourceMode.FAKE_FULL_AUTO,
    *,
    scenario_id: str | None = "scenario-fog-hotel",
    party_id: str | None = "party-fog-hotel",
    artifact_refs: tuple[AiSandboxRunArtifactRef, ...] | None = None,
    safety_scan_summary: AiSandboxSafetyScanSummary | None = None,
    history_entry: AiSandboxRunHistoryEntry | None = None,
    metadata: dict[str, str] | None = None,
) -> AiSandboxRunArtifactManifest:
    artifacts = artifact_refs if artifact_refs is not None else _artifacts()
    safety = safety_scan_summary if safety_scan_summary is not None else _scan(
        artifact_ids=tuple(artifact.artifact_id for artifact in artifacts)
    )
    history = history_entry or _history(
        source_mode=source_mode,
        scenario_id=scenario_id,
        party_id=party_id,
    )
    return AiSandboxRunArtifactManifest.build(
        manifest_id="manifest-run-001",
        run_id="run-001",
        source_mode=source_mode,
        scenario_id=scenario_id,
        party_id=party_id,
        artifact_refs=artifacts,
        report_ref=_report(),
        safety_scan_summary=safety,
        review_handoff_readiness=_handoff(),
        replay_export_ref=_replay(),
        history_entry=history,
        manifest_fingerprint="fp-manifest",
        metadata=metadata or {"artifact_only": "true"},
        not_authoritative=True,
        canonical_state_mutated=False,
        db_written=False,
        provider_called=source_mode != AiSandboxRunSourceMode.FAKE_FULL_AUTO,
        real_provider_called=source_mode == AiSandboxRunSourceMode.MANUAL_PROVIDER_SMOKE,
        process_manager_used=False,
        retry_used=False,
        auto_approved=False,
        table_loop_used=False,
        review_enqueued=False,
    )


def _artifacts() -> tuple[AiSandboxRunArtifactRef, ...]:
    return (
        _artifact("run-json", AiSandboxRunArtifactKind.RUN_JSON),
        _artifact("preview-md", AiSandboxRunArtifactKind.MARKDOWN_PREVIEW),
        _artifact("summary-md", AiSandboxRunArtifactKind.RUN_SUMMARY),
        _artifact("html-report", AiSandboxRunArtifactKind.HTML_REPORT),
        _artifact("visual-json", AiSandboxRunArtifactKind.VISUAL_SMOKE_JSON),
    )


def _artifact(
    artifact_id: str,
    kind: AiSandboxRunArtifactKind,
) -> AiSandboxRunArtifactRef:
    return AiSandboxRunArtifactRef.build(
        artifact_id=artifact_id,
        kind=kind,
        path=f"build-artifacts/local-model-baseline/phase20b/{artifact_id}.artifact",
        path_fingerprint=f"fp-path-{artifact_id}",
        content_fingerprint=f"fp-content-{artifact_id}",
        byte_size=128,
        required_for_replay=kind in {AiSandboxRunArtifactKind.RUN_JSON, AiSandboxRunArtifactKind.REPLAY_EXPORT},
        safe_to_share=True,
        metadata={"storage": "fingerprint_only"},
    )


def _report() -> AiSandboxReportArtifactRef:
    return AiSandboxReportArtifactRef.build(
        report_id="report-001",
        html_artifact_id="html-report",
        markdown_artifact_id="preview-md",
        visual_smoke_artifact_ids=("visual-json",),
        report_fingerprint="fp-report",
        metadata={"surface": "html_visual_smoke"},
    )


def _scan(
    *,
    passed: bool = True,
    artifact_ids: tuple[str, ...] = ("run-json", "preview-md", "summary-md", "html-report", "visual-json"),
) -> AiSandboxSafetyScanSummary:
    return AiSandboxSafetyScanSummary.build(
        scan_id="scan-001",
        scanned_artifact_ids=artifact_ids,
        forbidden_marker_count=0 if passed else 1,
        misleading_wording_count=0,
        passed=passed,
        scanner_fingerprint="fp-scanner",
        metadata={"scan": "artifact_text"},
    )


def _handoff() -> AiSandboxReviewHandoffReadiness:
    return AiSandboxReviewHandoffReadiness.build(
        ready_for_handoff=True,
        handoff_package_artifact_id=None,
        requires_human_review=True,
        creates_draft_action=False,
        creates_reviewed_action=False,
        creates_authoritative_action=False,
        metadata={"handoff": "metadata_only"},
    )


def _replay() -> AiSandboxReplayExportRef:
    return AiSandboxReplayExportRef.build(
        export_id="replay-export-001",
        artifact_id=None,
        state_fingerprint="fp-final-state",
        timeline_event_count=3,
        actor_order=("keeper", "investigator-1", "investigator-2"),
        metadata={"replay": "fingerprint_only"},
        not_canonical_session_snapshot=True,
    )


def _history(
    *,
    source_mode: AiSandboxRunSourceMode = AiSandboxRunSourceMode.FAKE_FULL_AUTO,
    scenario_id: str | None = "scenario-fog-hotel",
    party_id: str | None = "party-fog-hotel",
    actor_order: tuple[str, ...] = ("keeper", "investigator-1", "investigator-2"),
    stop_reason: str = "max_rounds_reached",
    run_summary_artifact_id: str | None = "summary-md",
) -> AiSandboxRunHistoryEntry:
    return AiSandboxRunHistoryEntry.build(
        history_entry_id="history-run-001",
        run_id="run-001",
        source_mode=source_mode,
        scenario_id=scenario_id,
        party_id=party_id,
        stop_reason=stop_reason,
        rounds_completed=1,
        actor_order=actor_order,
        final_state_fingerprint="fp-final-state",
        observer_report_id="observer-report-001",
        run_summary_artifact_id=run_summary_artifact_id,
        manifest_fingerprint="fp-manifest",
        created_at_label="phase20b-contract",
        metadata={"history": "not_canonical_timeline"},
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _assert_marker_rejected(
    marker: str,
    expected_code: AiSandboxArtifactManifestViolationCode,
) -> None:
    manifest = _manifest(metadata={"marker": marker})

    assert _has_code(POLICY.validate_manifest(manifest), expected_code)


def _has_code(result: object, code: AiSandboxArtifactManifestViolationCode) -> bool:
    violations = getattr(result, "violations")
    return any(violation.code == code for violation in violations)
