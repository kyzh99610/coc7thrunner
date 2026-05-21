from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_review_handoff_contract import (
    AiSandboxReviewHandoffCandidateKind,
    AiSandboxReviewHandoffCandidateRef,
    AiSandboxReviewHandoffPackage,
    AiSandboxReviewHandoffPackageKind,
    AiSandboxReviewHandoffPolicy,
    AiSandboxReviewHandoffValidationResult,
    AiSandboxReviewHandoffViolationCode,
)


POLICY = AiSandboxReviewHandoffPolicy()


def test_valid_handoff_package_validates() -> None:
    assert POLICY.validate_package(_package()).is_valid


def test_handoff_candidates_reference_artifact_timeline_and_consequence_ids() -> None:
    package = _package(
        candidate_refs=(
            _candidate("artifact-candidate", artifact_id="artifact-run-json"),
            _candidate("timeline-candidate", timeline_event_id="event-1"),
            _candidate("consequence-candidate", consequence_id="consequence-1"),
        )
    )

    assert POLICY.validate_package(package).is_valid
    refs = package.candidate_refs
    assert refs[0].artifact_id == "artifact-run-json"
    assert refs[1].timeline_event_id == "event-1"
    assert refs[2].consequence_id == "consequence-1"


def test_rejects_missing_package_id() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), package_id="")),
        AiSandboxReviewHandoffViolationCode.MISSING_PACKAGE_ID,
    )


def test_rejects_missing_run_id() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), run_id="")),
        AiSandboxReviewHandoffViolationCode.MISSING_RUN_ID,
    )


def test_rejects_missing_manifest_id() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), source_manifest_id="")),
        AiSandboxReviewHandoffViolationCode.MISSING_MANIFEST_ID,
    )


def test_rejects_creates_draft_action_true() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), creates_draft_action=True)),
        AiSandboxReviewHandoffViolationCode.DRAFT_ACTION_CREATION_REJECTED,
    )


def test_rejects_creates_reviewed_action_true() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), creates_reviewed_action=True)),
        AiSandboxReviewHandoffViolationCode.REVIEWED_ACTION_CREATION_REJECTED,
    )


def test_rejects_creates_authoritative_action_true() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), creates_authoritative_action=True)),
        AiSandboxReviewHandoffViolationCode.AUTHORITATIVE_ACTION_CREATION_REJECTED,
    )


def test_rejects_review_enqueued_true() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), review_enqueued=True)),
        AiSandboxReviewHandoffViolationCode.REVIEW_ENQUEUE_REJECTED,
    )


def test_rejects_canonical_state_mutated_true() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), canonical_state_mutated=True)),
        AiSandboxReviewHandoffViolationCode.CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_table_loop_used_true() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), table_loop_used=True)),
        AiSandboxReviewHandoffViolationCode.TABLE_LOOP_REJECTED,
    )


def test_rejects_auto_approved_true() -> None:
    assert _has_code(
        POLICY.validate_package(replace(_package(), auto_approved=True)),
        AiSandboxReviewHandoffViolationCode.AUTO_APPROVE_REJECTED,
    )


def test_rejects_candidate_without_evidence_ref() -> None:
    candidate = _candidate(
        "candidate-without-ref",
        artifact_id=None,
        timeline_event_id=None,
        consequence_id=None,
        replay_frame_id=None,
    )

    assert _has_code(
        POLICY.validate_package(_package(candidate_refs=(candidate,))),
        AiSandboxReviewHandoffViolationCode.MISSING_CANDIDATE_EVIDENCE_REF,
    )


def test_rejects_candidate_affects_behavior_memory() -> None:
    candidate = replace(_candidate("candidate-1"), affects_behavior_memory=True)

    assert _has_code(
        POLICY.validate_package(_package(candidate_refs=(candidate,))),
        AiSandboxReviewHandoffViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED,
    )


@pytest.mark.parametrize(
    ("marker", "code"),
    (
        ("raw_context", AiSandboxReviewHandoffViolationCode.RAW_MARKER_REJECTED),
        ("raw_provider_envelope", AiSandboxReviewHandoffViolationCode.RAW_MARKER_REJECTED),
        ("raw_model_output", AiSandboxReviewHandoffViolationCode.RAW_MARKER_REJECTED),
        ("session_json", AiSandboxReviewHandoffViolationCode.RAW_MARKER_REJECTED),
        ("private_notes", AiSandboxReviewHandoffViolationCode.SECRET_MARKER_REJECTED),
        ("secret_state_refs", AiSandboxReviewHandoffViolationCode.SECRET_MARKER_REJECTED),
        ("AI_PLAYER_SECRET_MARKER", AiSandboxReviewHandoffViolationCode.SECRET_MARKER_REJECTED),
        ("authoritative_apply", AiSandboxReviewHandoffViolationCode.AUTHORITATIVE_MARKER_REJECTED),
        ("enqueue_review", AiSandboxReviewHandoffViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED),
        ("approve_action", AiSandboxReviewHandoffViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED),
        ("table_loop", AiSandboxReviewHandoffViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED),
        ("production_ai_enabled", AiSandboxReviewHandoffViolationCode.PRODUCTION_MARKER_REJECTED),
        ("autonomous_canonical", AiSandboxReviewHandoffViolationCode.PRODUCTION_MARKER_REJECTED),
        ("canonical_progression", AiSandboxReviewHandoffViolationCode.PRODUCTION_MARKER_REJECTED),
    ),
)
def test_rejects_forbidden_markers(
    marker: str,
    code: AiSandboxReviewHandoffViolationCode,
) -> None:
    package = _package(metadata={"marker": marker})

    assert _has_code(POLICY.validate_package(package), code)


def test_handoff_fingerprint_deterministic() -> None:
    first = POLICY.compute_handoff_fingerprint(_package())
    second = POLICY.compute_handoff_fingerprint(_package())

    assert first == second


def test_changing_candidate_set_changes_fingerprint() -> None:
    first = POLICY.compute_handoff_fingerprint(_package())
    changed = POLICY.compute_handoff_fingerprint(
        _package(
            candidate_refs=(
                _candidate("candidate-1", artifact_id="artifact-1"),
                _candidate("candidate-2", timeline_event_id="event-2"),
            )
        )
    )

    assert first != changed


def test_dependency_boundary_module_does_not_import_runtime_services() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_review_handoff_contract.py"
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


def _package(**overrides: object) -> AiSandboxReviewHandoffPackage:
    values: dict[str, object] = {
        "package_id": "handoff-package-1",
        "run_id": "run-1",
        "source_manifest_id": "manifest-1",
        "source_history_entry_id": "history-1",
        "replay_package_id": "replay-package-1",
        "export_package_id": "export-package-1",
        "package_kind": AiSandboxReviewHandoffPackageKind.REVIEW_READY_ARTIFACT,
        "candidate_refs": (_candidate("candidate-1"),),
        "handoff_fingerprint": "fp-handoff",
        "metadata": {"source": "contract-test"},
        "requires_human_review": True,
        "creates_draft_action": False,
        "creates_reviewed_action": False,
        "creates_authoritative_action": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "not_authoritative": True,
        "db_written": False,
        "table_loop_used": False,
        "auto_approved": False,
        "ignored_outputs_affect_behavior_memory": False,
    }
    values.update(overrides)
    return AiSandboxReviewHandoffPackage.build(**values)


def _candidate(
    candidate_id: str,
    *,
    artifact_id: str | None = "artifact-1",
    timeline_event_id: str | None = None,
    consequence_id: str | None = None,
    replay_frame_id: str | None = None,
) -> AiSandboxReviewHandoffCandidateRef:
    return AiSandboxReviewHandoffCandidateRef.build(
        candidate_id=candidate_id,
        candidate_kind=AiSandboxReviewHandoffCandidateKind.ARTIFACT_REF,
        artifact_id=artifact_id,
        timeline_event_id=timeline_event_id,
        consequence_id=consequence_id,
        replay_frame_id=replay_frame_id,
        summary_fingerprint="fp-summary",
        risk_level="requires_review",
        metadata={"source": "candidate-test"},
        not_authoritative=True,
        canonical_state_mutated=False,
        evidence_only=True,
        affects_behavior_memory=False,
    )


def _has_code(
    validation: AiSandboxReviewHandoffValidationResult,
    code: AiSandboxReviewHandoffViolationCode,
) -> bool:
    return any(violation.code == code for violation in validation.violations)
