from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from coc_runner.application.ai_sandbox_pause_resume_contract import (
    AiSandboxActorCursor,
    AiSandboxCheckpointSafetyScanSummary,
    AiSandboxPauseCheckpointRef,
    AiSandboxPauseReason,
    AiSandboxPauseResumePolicy,
    AiSandboxResumeMode,
    AiSandboxResumePlan,
    AiSandboxResumeRequest,
    AiSandboxResumeViolationCode,
)


POLICY = AiSandboxPauseResumePolicy()


def test_valid_pause_checkpoint_validates() -> None:
    result = POLICY.validate_checkpoint(_checkpoint())

    assert result.is_valid


def test_valid_resume_request_builds_plan() -> None:
    plan = POLICY.build_resume_plan(_request())

    assert isinstance(plan, AiSandboxResumePlan)


def test_resume_plan_references_checkpoint() -> None:
    checkpoint = _checkpoint()
    plan = POLICY.build_resume_plan(_request(checkpoint_ref=checkpoint))

    assert isinstance(plan, AiSandboxResumePlan)
    assert plan.checkpoint_id == checkpoint.checkpoint_id
    assert plan.manifest_id == checkpoint.manifest_id
    assert plan.history_entry_id == checkpoint.history_entry_id


def test_resume_plan_preserves_next_actor_cursor() -> None:
    checkpoint = _checkpoint(next_actor_cursor=_cursor(actor_id="investigator-2"))
    plan = POLICY.build_resume_plan(_request(checkpoint_ref=checkpoint))

    assert isinstance(plan, AiSandboxResumePlan)
    assert plan.next_actor_cursor is not None
    assert plan.next_actor_cursor.actor_id == "investigator-2"


def test_rejects_missing_checkpoint_id() -> None:
    assert _has_code(
        POLICY.validate_checkpoint(replace(_checkpoint(), checkpoint_id="")),
        AiSandboxResumeViolationCode.MISSING_CHECKPOINT_ID,
    )


def test_rejects_missing_run_id() -> None:
    assert _has_code(
        POLICY.validate_checkpoint(replace(_checkpoint(), run_id="")),
        AiSandboxResumeViolationCode.MISSING_RUN_ID,
    )


def test_rejects_missing_manifest_id() -> None:
    assert _has_code(
        POLICY.validate_checkpoint(replace(_checkpoint(), manifest_id="")),
        AiSandboxResumeViolationCode.MISSING_MANIFEST_ID,
    )


def test_rejects_missing_history_entry_id() -> None:
    assert _has_code(
        POLICY.validate_checkpoint(replace(_checkpoint(), history_entry_id="")),
        AiSandboxResumeViolationCode.MISSING_HISTORY_ENTRY_ID,
    )


def test_rejects_missing_state_fingerprint() -> None:
    assert _has_code(
        POLICY.validate_checkpoint(replace(_checkpoint(), state_fingerprint="")),
        AiSandboxResumeViolationCode.MISSING_STATE_FINGERPRINT,
    )


def test_rejects_missing_pause_reason() -> None:
    assert _has_code(
        POLICY.validate_checkpoint(replace(_checkpoint(), pause_reason=None)),
        AiSandboxResumeViolationCode.MISSING_PAUSE_REASON,
    )


def test_rejects_checkpoint_not_authoritative_false() -> None:
    assert _has_code(
        POLICY.validate_checkpoint(replace(_checkpoint(), not_authoritative=False)),
        AiSandboxResumeViolationCode.CHECKPOINT_NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_checkpoint_canonical_session_snapshot() -> None:
    assert _has_code(
        POLICY.validate_checkpoint(replace(_checkpoint(), not_canonical_session_snapshot=False)),
        AiSandboxResumeViolationCode.CHECKPOINT_NOT_CANONICAL_SNAPSHOT_REQUIRED,
    )


def test_rejects_checkpoint_canonical_state_mutated_true() -> None:
    assert _has_code(
        POLICY.validate_checkpoint(replace(_checkpoint(), canonical_state_mutated=True)),
        AiSandboxResumeViolationCode.CHECKPOINT_CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_negative_cursor_round_index() -> None:
    checkpoint = _checkpoint(next_actor_cursor=replace(_cursor(), round_index=-1))

    assert _has_code(
        POLICY.validate_checkpoint(checkpoint),
        AiSandboxResumeViolationCode.INVALID_CURSOR_ROUND_INDEX,
    )


def test_rejects_negative_cursor_actor_order_index() -> None:
    checkpoint = _checkpoint(next_actor_cursor=replace(_cursor(), actor_order_index=-1))

    assert _has_code(
        POLICY.validate_checkpoint(checkpoint),
        AiSandboxResumeViolationCode.INVALID_CURSOR_ACTOR_ORDER_INDEX,
    )


def test_rejects_cursor_missing_actor_id() -> None:
    checkpoint = _checkpoint(next_actor_cursor=replace(_cursor(), actor_id=""))

    assert _has_code(
        POLICY.validate_checkpoint(checkpoint),
        AiSandboxResumeViolationCode.MISSING_CURSOR_ACTOR_ID,
    )


def test_rejects_cursor_missing_fingerprint() -> None:
    checkpoint = _checkpoint(next_actor_cursor=replace(_cursor(), cursor_fingerprint=""))

    assert _has_code(
        POLICY.validate_checkpoint(checkpoint),
        AiSandboxResumeViolationCode.MISSING_CURSOR_FINGERPRINT,
    )


def test_rejects_missing_request_id() -> None:
    assert _has_code(
        POLICY.validate_resume_request(replace(_request(), request_id="")),
        AiSandboxResumeViolationCode.MISSING_REQUEST_ID,
    )


def test_rejects_missing_checkpoint_ref() -> None:
    assert _has_code(
        POLICY.validate_resume_request(replace(_request(), checkpoint_ref=None)),
        AiSandboxResumeViolationCode.MISSING_CHECKPOINT_REF,
    )


def test_rejects_state_fingerprint_mismatch() -> None:
    assert _has_code(
        POLICY.validate_resume_request(replace(_request(), expected_state_fingerprint="fp-other")),
        AiSandboxResumeViolationCode.STATE_FINGERPRINT_MISMATCH,
    )


def test_rejects_missing_expected_manifest_fingerprint() -> None:
    assert _has_code(
        POLICY.validate_resume_request(replace(_request(), expected_manifest_fingerprint="")),
        AiSandboxResumeViolationCode.MISSING_EXPECTED_MANIFEST_FINGERPRINT,
    )


def test_requires_sandbox_only_ack() -> None:
    assert _has_code(
        POLICY.validate_resume_request(replace(_request(), sandbox_only_ack=False)),
        AiSandboxResumeViolationCode.SANDBOX_ONLY_ACK_REQUIRED,
    )


def test_requires_non_authoritative_ack() -> None:
    assert _has_code(
        POLICY.validate_resume_request(replace(_request(), non_authoritative_ack=False)),
        AiSandboxResumeViolationCode.NON_AUTHORITATIVE_ACK_REQUIRED,
    )


def test_requires_not_production_session_resume_ack() -> None:
    assert _has_code(
        POLICY.validate_resume_request(
            replace(_request(), not_production_session_resume_ack=False)
        ),
        AiSandboxResumeViolationCode.NOT_PRODUCTION_SESSION_RESUME_ACK_REQUIRED,
    )


def test_rejects_output_traversal() -> None:
    assert _has_code(
        POLICY.validate_resume_request(replace(_request(), output_dir="../escape")),
        AiSandboxResumeViolationCode.INVALID_OUTPUT_DIR,
    )


def test_rejects_data_coc_runner_db() -> None:
    assert _has_code(
        POLICY.validate_resume_request(replace(_request(), output_dir="data/coc_runner.db")),
        AiSandboxResumeViolationCode.PRODUCTION_DB_PATH_REJECTED,
    )


def test_rejects_raw_context_marker() -> None:
    _assert_marker_rejected("raw_context", AiSandboxResumeViolationCode.RAW_MARKER_REJECTED)


def test_rejects_raw_provider_envelope_marker() -> None:
    _assert_marker_rejected(
        "raw_provider_envelope",
        AiSandboxResumeViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_raw_model_output_marker() -> None:
    _assert_marker_rejected("raw_model_output", AiSandboxResumeViolationCode.RAW_MARKER_REJECTED)


def test_rejects_session_json_marker() -> None:
    _assert_marker_rejected("session_json", AiSandboxResumeViolationCode.RAW_MARKER_REJECTED)


def test_rejects_private_notes_marker() -> None:
    _assert_marker_rejected("private_notes", AiSandboxResumeViolationCode.SECRET_MARKER_REJECTED)


def test_rejects_secret_state_refs_marker() -> None:
    _assert_marker_rejected(
        "secret_state_refs",
        AiSandboxResumeViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_ai_player_secret_marker() -> None:
    _assert_marker_rejected(
        "AI_PLAYER_SECRET_MARKER",
        AiSandboxResumeViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_authoritative_apply_marker() -> None:
    _assert_marker_rejected(
        "authoritative_apply",
        AiSandboxResumeViolationCode.AUTHORITATIVE_MARKER_REJECTED,
    )


def test_rejects_enqueue_review_marker() -> None:
    _assert_marker_rejected(
        "enqueue_review",
        AiSandboxResumeViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_approve_action_marker() -> None:
    _assert_marker_rejected(
        "approve_action",
        AiSandboxResumeViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_table_loop_marker() -> None:
    _assert_marker_rejected(
        "table_loop",
        AiSandboxResumeViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_production_ai_enabled_marker() -> None:
    _assert_marker_rejected(
        "production AI enabled",
        AiSandboxResumeViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_rejects_autonomous_canonical_marker() -> None:
    _assert_marker_rejected(
        "autonomous canonical",
        AiSandboxResumeViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_rejects_canonical_progression_marker() -> None:
    _assert_marker_rejected(
        "canonical progression",
        AiSandboxResumeViolationCode.PRODUCTION_MARKER_REJECTED,
    )


def test_checkpoint_fingerprint_deterministic() -> None:
    checkpoint = _checkpoint()

    assert POLICY.compute_checkpoint_fingerprint(checkpoint) == POLICY.compute_checkpoint_fingerprint(checkpoint)


def test_changing_cursor_changes_checkpoint_fingerprint() -> None:
    left = _checkpoint(next_actor_cursor=_cursor(actor_id="investigator-1"))
    right = _checkpoint(next_actor_cursor=_cursor(actor_id="investigator-2"))

    assert POLICY.compute_checkpoint_fingerprint(left) != POLICY.compute_checkpoint_fingerprint(right)


def test_resume_plan_fingerprint_deterministic() -> None:
    plan = POLICY.build_resume_plan(_request())

    assert isinstance(plan, AiSandboxResumePlan)
    assert POLICY.compute_resume_plan_fingerprint(plan) == POLICY.compute_resume_plan_fingerprint(plan)


def test_resume_plan_not_canonical_session_snapshot() -> None:
    plan = POLICY.build_resume_plan(_request())

    assert isinstance(plan, AiSandboxResumePlan)
    assert plan.not_canonical_session_snapshot


def test_resume_plan_requires_human_review_for_handoff() -> None:
    plan = POLICY.build_resume_plan(_request())

    assert isinstance(plan, AiSandboxResumePlan)
    assert plan.requires_human_review_for_handoff


def test_dependency_boundary_has_no_forbidden_imports() -> None:
    source = Path("src/coc_runner/application/ai_sandbox_pause_resume_contract.py").read_text(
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


def _cursor(
    *,
    actor_id: str = "investigator-1",
    round_index: int = 1,
    actor_order_index: int = 1,
) -> AiSandboxActorCursor:
    return AiSandboxActorCursor.build(
        round_index=round_index,
        actor_order_index=actor_order_index,
        actor_id=actor_id,
        actor_role="player",
        cursor_fingerprint=f"fp-cursor-{actor_id}",
        metadata={"cursor": "fingerprint_only"},
    )


def _scan() -> AiSandboxCheckpointSafetyScanSummary:
    return AiSandboxCheckpointSafetyScanSummary.build(
        scan_id="checkpoint-scan-001",
        checkpoint_id="checkpoint-001",
        forbidden_marker_count=0,
        misleading_wording_count=0,
        passed=True,
        scanner_fingerprint="fp-checkpoint-scanner",
        metadata={"scan": "checkpoint_metadata"},
    )


def _checkpoint(
    *,
    next_actor_cursor: AiSandboxActorCursor | None = None,
    metadata: dict[str, str] | None = None,
) -> AiSandboxPauseCheckpointRef:
    return AiSandboxPauseCheckpointRef.build(
        checkpoint_id="checkpoint-001",
        run_id="run-001",
        manifest_id="manifest-run-001",
        history_entry_id="history-run-001",
        state_fingerprint="fp-state-001",
        next_actor_cursor=next_actor_cursor if next_actor_cursor is not None else _cursor(),
        pause_reason=AiSandboxPauseReason.USER_PAUSE,
        checkpoint_artifact_id="checkpoint-artifact-001",
        created_at_label="phase20c-contract",
        safety_scan_summary=_scan(),
        metadata=metadata or {"checkpoint": "sandbox_only"},
        not_authoritative=True,
        not_canonical_session_snapshot=True,
        canonical_state_mutated=False,
    )


def _request(
    *,
    checkpoint_ref: AiSandboxPauseCheckpointRef | None = None,
    metadata: dict[str, str] | None = None,
) -> AiSandboxResumeRequest:
    checkpoint = checkpoint_ref if checkpoint_ref is not None else _checkpoint()
    return AiSandboxResumeRequest.build(
        request_id="resume-request-001",
        checkpoint_ref=checkpoint,
        resume_mode=AiSandboxResumeMode.FAKE_FULL_AUTO,
        expected_state_fingerprint=checkpoint.state_fingerprint,
        expected_manifest_fingerprint="fp-manifest-001",
        output_dir="build-artifacts/local-model-baseline/phase20c",
        requested_by="test",
        metadata=metadata or {"resume": "sandbox_only"},
        sandbox_only_ack=True,
        non_authoritative_ack=True,
        not_production_session_resume_ack=True,
    )


def _assert_marker_rejected(marker: str, expected_code: AiSandboxResumeViolationCode) -> None:
    result = POLICY.validate_resume_request(_request(metadata={"marker": marker}))

    assert _has_code(result, expected_code)


def _has_code(result: object, code: AiSandboxResumeViolationCode) -> bool:
    violations = getattr(result, "violations")
    return any(violation.code == code for violation in violations)
