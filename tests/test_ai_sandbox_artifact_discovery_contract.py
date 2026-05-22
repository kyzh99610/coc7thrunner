from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_artifact_discovery_contract import (
    AiSandboxArtifactDiscoveryCandidateKind,
    AiSandboxArtifactDiscoveryPolicy,
    AiSandboxArtifactDiscoveryRequest,
    AiSandboxArtifactDiscoveryResult,
    AiSandboxArtifactDiscoverySafetyStatus,
    AiSandboxArtifactDiscoverySourceKind,
    AiSandboxArtifactDiscoverySourceRoot,
    AiSandboxArtifactDiscoverySummary,
    AiSandboxArtifactDiscoveryValidationResult,
    AiSandboxArtifactDiscoveryViolationCode,
    AiSandboxArtifactManifestCandidate,
    AiSandboxArtifactPathCandidate,
)


POLICY = AiSandboxArtifactDiscoveryPolicy()


def test_valid_source_root_validates() -> None:
    assert POLICY.validate_source_root(_root()).is_valid


def test_valid_discovery_request_validates() -> None:
    assert POLICY.validate_request(_request()).is_valid


def test_valid_path_candidate_validates() -> None:
    assert POLICY.validate_candidate(_candidate(), (_root(),)).is_valid


def test_valid_manifest_candidate_validates() -> None:
    assert POLICY.validate_manifest_candidate(_manifest_candidate(), (_candidate(),)).is_valid


def test_valid_discovery_result_validates() -> None:
    result = _result()

    assert POLICY.validate_result(result, _request()).is_valid


def test_summary_records_no_files_read() -> None:
    summary = POLICY.build_discovery_summary(_request(), (_candidate(),), (_manifest_candidate(),))

    assert summary.no_files_read is True
    assert summary.no_db_read is True
    assert summary.no_provider_call is True


def test_rejects_missing_source_root_id() -> None:
    assert _has_code(
        POLICY.validate_source_root(replace(_root(), source_root_id="")),
        AiSandboxArtifactDiscoveryViolationCode.MISSING_SOURCE_ROOT_ID,
    )


def test_rejects_missing_root_fingerprint() -> None:
    assert _has_code(
        POLICY.validate_source_root(replace(_root(), root_fingerprint="")),
        AiSandboxArtifactDiscoveryViolationCode.MISSING_ROOT_FINGERPRINT,
    )


def test_rejects_source_root_runtime_read_false() -> None:
    assert _has_code(
        POLICY.validate_source_root(replace(_root(), no_runtime_read=False)),
        AiSandboxArtifactDiscoveryViolationCode.RUNTIME_READ_REJECTED,
    )


def test_rejects_missing_request_id() -> None:
    assert _has_code(
        POLICY.validate_request(replace(_request(), request_id="")),
        AiSandboxArtifactDiscoveryViolationCode.MISSING_REQUEST_ID,
    )


def test_rejects_request_without_source_roots() -> None:
    assert _has_code(
        POLICY.validate_request(replace(_request(), source_roots=())),
        AiSandboxArtifactDiscoveryViolationCode.MISSING_SOURCE_ROOTS,
    )


def test_requires_no_filesystem_scan_ack() -> None:
    assert _has_code(
        POLICY.validate_request(replace(_request(), no_filesystem_scan_ack=False)),
        AiSandboxArtifactDiscoveryViolationCode.FILESYSTEM_SCAN_ACK_REQUIRED,
    )


def test_requires_no_db_read_ack() -> None:
    assert _has_code(
        POLICY.validate_request(replace(_request(), no_db_read_ack=False)),
        AiSandboxArtifactDiscoveryViolationCode.DB_READ_ACK_REQUIRED,
    )


def test_requires_no_provider_ack() -> None:
    assert _has_code(
        POLICY.validate_request(replace(_request(), no_provider_ack=False)),
        AiSandboxArtifactDiscoveryViolationCode.PROVIDER_ACK_REQUIRED,
    )


def test_requires_artifact_only_ack() -> None:
    assert _has_code(
        POLICY.validate_request(replace(_request(), artifact_only_ack=False)),
        AiSandboxArtifactDiscoveryViolationCode.ARTIFACT_ONLY_ACK_REQUIRED,
    )


def test_rejects_candidate_missing_id() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), candidate_id=""), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.MISSING_CANDIDATE_ID,
    )


def test_rejects_candidate_unknown_source_root() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), source_root_id="unknown-root"), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.UNKNOWN_SOURCE_ROOT_ID,
    )


def test_rejects_candidate_missing_relative_path() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), relative_path_label=""), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.MISSING_RELATIVE_PATH_LABEL,
    )


def test_rejects_absolute_production_path() -> None:
    assert _has_code(
        POLICY.validate_candidate(
            replace(_candidate(), relative_path_label="D:/dev/coc7thrunner/build-artifacts/run.json"),
            (_root(),),
        ),
        AiSandboxArtifactDiscoveryViolationCode.INVALID_CANDIDATE_PATH,
    )


def test_rejects_path_traversal() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), relative_path_label="../secret/run.json"), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.INVALID_CANDIDATE_PATH,
    )


def test_rejects_data_coc_runner_db() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), relative_path_label="data/coc_runner.db"), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_DB_PATH_REJECTED,
    )


def test_rejects_missing_candidate_kind() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), candidate_kind=None), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.MISSING_CANDIDATE_KIND,
    )


def test_rejects_missing_path_fingerprint() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), path_fingerprint=""), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.MISSING_PATH_FINGERPRINT,
    )


def test_rejects_candidate_not_authoritative_false() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), not_authoritative=False), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_candidate_canonical_state_mutated_true() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), canonical_state_mutated=True), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_candidate_db_written_true() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), db_written=True), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.DB_WRITE_REJECTED,
    )


def test_rejects_candidate_review_enqueued_true() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), review_enqueued=True), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.REVIEW_ENQUEUE_REJECTED,
    )


def test_rejects_candidate_table_loop_used_true() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), table_loop_used=True), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.TABLE_LOOP_REJECTED,
    )


def test_rejects_candidate_behavior_memory_updated_true() -> None:
    assert _has_code(
        POLICY.validate_candidate(replace(_candidate(), behavior_memory_updated=True), (_root(),)),
        AiSandboxArtifactDiscoveryViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED,
    )


def test_rejects_manifest_candidate_missing_id() -> None:
    assert _has_code(
        POLICY.validate_manifest_candidate(
            replace(_manifest_candidate(), manifest_candidate_id=""),
            (_candidate(),),
        ),
        AiSandboxArtifactDiscoveryViolationCode.MISSING_MANIFEST_CANDIDATE_ID,
    )


def test_rejects_manifest_candidate_unknown_candidate_id() -> None:
    assert _has_code(
        POLICY.validate_manifest_candidate(
            replace(_manifest_candidate(), candidate_ids=("unknown-candidate",)),
            (_candidate(),),
        ),
        AiSandboxArtifactDiscoveryViolationCode.UNKNOWN_MANIFEST_CANDIDATE_ID,
    )


def test_rejects_manifest_candidate_discovery_only_false() -> None:
    assert _has_code(
        POLICY.validate_manifest_candidate(
            replace(_manifest_candidate(), discovery_only=False),
            (_candidate(),),
        ),
        AiSandboxArtifactDiscoveryViolationCode.DISCOVERY_ONLY_REQUIRED,
    )


def test_rejects_manifest_candidate_source_of_truth_true() -> None:
    assert _has_code(
        POLICY.validate_manifest_candidate(
            replace(_manifest_candidate(), not_source_of_truth=False),
            (_candidate(),),
        ),
        AiSandboxArtifactDiscoveryViolationCode.NOT_SOURCE_OF_TRUTH_REQUIRED,
    )


def test_rejects_summary_files_read_false() -> None:
    result = _result(summary=replace(_summary(), no_files_read=False))

    assert _has_code(POLICY.validate_result(result, _request()), AiSandboxArtifactDiscoveryViolationCode.FILES_READ_REJECTED)


def test_rejects_summary_db_read_false() -> None:
    result = _result(summary=replace(_summary(), no_db_read=False))

    assert _has_code(POLICY.validate_result(result, _request()), AiSandboxArtifactDiscoveryViolationCode.DB_READ_REJECTED)


def test_rejects_summary_provider_call_true() -> None:
    result = _result(summary=replace(_summary(), no_provider_call=False))

    assert _has_code(POLICY.validate_result(result, _request()), AiSandboxArtifactDiscoveryViolationCode.PROVIDER_CALL_REJECTED)


def test_rejects_duplicate_candidate_ids() -> None:
    result = _result(candidates=(_candidate(), _candidate()))

    assert _has_code(POLICY.validate_result(result, _request()), AiSandboxArtifactDiscoveryViolationCode.DUPLICATE_CANDIDATE_ID)


def test_rejects_duplicate_manifest_candidate_ids() -> None:
    result = _result(manifest_candidates=(_manifest_candidate(), _manifest_candidate()))

    assert _has_code(
        POLICY.validate_result(result, _request()),
        AiSandboxArtifactDiscoveryViolationCode.DUPLICATE_MANIFEST_CANDIDATE_ID,
    )


@pytest.mark.parametrize(
    ("marker", "code"),
    (
        ("raw_context", AiSandboxArtifactDiscoveryViolationCode.RAW_MARKER_REJECTED),
        ("raw_provider_envelope", AiSandboxArtifactDiscoveryViolationCode.RAW_MARKER_REJECTED),
        ("raw_model_output", AiSandboxArtifactDiscoveryViolationCode.RAW_MARKER_REJECTED),
        ("session_json", AiSandboxArtifactDiscoveryViolationCode.RAW_MARKER_REJECTED),
        ("private_notes", AiSandboxArtifactDiscoveryViolationCode.SECRET_MARKER_REJECTED),
        ("secret_state_refs", AiSandboxArtifactDiscoveryViolationCode.SECRET_MARKER_REJECTED),
        ("AI_PLAYER_SECRET_MARKER", AiSandboxArtifactDiscoveryViolationCode.SECRET_MARKER_REJECTED),
        ("authoritative_apply", AiSandboxArtifactDiscoveryViolationCode.AUTHORITATIVE_MARKER_REJECTED),
        ("enqueue_review", AiSandboxArtifactDiscoveryViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED),
        ("approve_action", AiSandboxArtifactDiscoveryViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED),
        ("table_loop", AiSandboxArtifactDiscoveryViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED),
        ("production_ai_enabled", AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_MARKER_REJECTED),
        ("autonomous_canonical", AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_MARKER_REJECTED),
        ("canonical_progression", AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_MARKER_REJECTED),
        ("production UI route enabled", AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_MARKER_REJECTED),
        ("real provider started", AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_MARKER_REJECTED),
        ("review was enqueued", AiSandboxArtifactDiscoveryViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED),
        ("canonical state updated", AiSandboxArtifactDiscoveryViolationCode.AUTHORITATIVE_MARKER_REJECTED),
        ("behavior memory updated", AiSandboxArtifactDiscoveryViolationCode.PRODUCTION_MARKER_REJECTED),
    ),
)
def test_rejects_forbidden_markers(
    marker: str,
    code: AiSandboxArtifactDiscoveryViolationCode,
) -> None:
    assert _has_code(
        POLICY.validate_candidate(_candidate(metadata={"marker": marker}), (_root(),)),
        code,
    )


def test_result_fingerprint_deterministic() -> None:
    result = _result()

    assert POLICY.compute_result_fingerprint(result) == POLICY.compute_result_fingerprint(result)


def test_changing_candidate_path_changes_result_fingerprint() -> None:
    first = _result()
    changed = _result(
        candidates=(
            replace(
                _candidate(),
                relative_path_label="phase22a/changed/review-handoff-package.json",
            ),
        )
    )

    assert POLICY.compute_result_fingerprint(first) != POLICY.compute_result_fingerprint(changed)


def test_changing_manifest_candidate_set_changes_result_fingerprint() -> None:
    first = _result()
    extra_candidate = _candidate(
        candidate_id="candidate-run-summary",
        relative_path_label="phase22a/run-summary.md",
        candidate_kind=AiSandboxArtifactDiscoveryCandidateKind.RUN_SUMMARY,
        path_fingerprint="fp-path-run-summary",
    )
    changed_manifest = replace(
        _manifest_candidate(),
        candidate_ids=("candidate-handoff-package", "candidate-run-summary"),
    )
    changed = _result(candidates=(_candidate(), extra_candidate), manifest_candidates=(changed_manifest,))

    assert POLICY.compute_result_fingerprint(first) != POLICY.compute_result_fingerprint(changed)


def test_dependency_boundary_has_no_runtime_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_discovery_contract.py"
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


def test_source_does_not_call_filesystem_runtime_apis() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_discovery_contract.py"
    ).read_text(encoding="utf-8")

    for forbidden in ("open(", ".read", ".glob", "os.listdir", ".iterdir", "Path("):
        assert forbidden not in source


def _root() -> AiSandboxArtifactDiscoverySourceRoot:
    return AiSandboxArtifactDiscoverySourceRoot.build(
        source_root_id="source-root-phase22a",
        source_kind=AiSandboxArtifactDiscoverySourceKind.LOCAL_MODEL_BASELINE,
        root_label="build-artifacts/local-model-baseline",
        root_fingerprint="fp-source-root-phase22a",
        allowed_relative_prefixes=("phase21p", "phase22a"),
        metadata={"storage": "fingerprint_only"},
        no_runtime_read=True,
    )


def _request() -> AiSandboxArtifactDiscoveryRequest:
    return AiSandboxArtifactDiscoveryRequest.build(
        request_id="discovery-request-phase22a",
        source_roots=(_root(),),
        allowed_candidate_kinds=(
            AiSandboxArtifactDiscoveryCandidateKind.REVIEW_HANDOFF_PACKAGE,
            AiSandboxArtifactDiscoveryCandidateKind.HTML_REPORT,
        ),
        include_skipped=True,
        include_visual_smoke=True,
        metadata={"mode": "contract_only"},
        no_filesystem_scan_ack=True,
        no_db_read_ack=True,
        no_provider_ack=True,
        artifact_only_ack=True,
    )


def _candidate(
    *,
    candidate_id: str = "candidate-handoff-package",
    relative_path_label: str = "phase22a/review-handoff-package.json",
    candidate_kind: AiSandboxArtifactDiscoveryCandidateKind | None = (
        AiSandboxArtifactDiscoveryCandidateKind.REVIEW_HANDOFF_PACKAGE
    ),
    path_fingerprint: str = "fp-path-handoff-package",
    metadata: dict[str, str] | None = None,
) -> AiSandboxArtifactPathCandidate:
    return AiSandboxArtifactPathCandidate.build(
        candidate_id=candidate_id,
        source_root_id="source-root-phase22a",
        relative_path_label=relative_path_label,
        candidate_kind=candidate_kind,
        path_fingerprint=path_fingerprint,
        content_fingerprint="fp-content-handoff-package",
        byte_size=2048,
        created_at_label="phase22a-contract",
        phase_label="phase22a",
        metadata=metadata or {"storage": "fingerprint_only"},
        not_authoritative=True,
        canonical_state_mutated=False,
        db_written=False,
        review_enqueued=False,
        table_loop_used=False,
        behavior_memory_updated=False,
    )


def _manifest_candidate() -> AiSandboxArtifactManifestCandidate:
    return AiSandboxArtifactManifestCandidate.build(
        manifest_candidate_id="manifest-candidate-handoff",
        run_id="run-fog-hotel-handoff",
        source_mode="review_handoff_preview",
        candidate_ids=("candidate-handoff-package",),
        inferred_artifact_kinds=(AiSandboxArtifactDiscoveryCandidateKind.REVIEW_HANDOFF_PACKAGE,),
        safety_status=AiSandboxArtifactDiscoverySafetyStatus.SAFE,
        forbidden_marker_count=0,
        misleading_wording_count=0,
        manifest_fingerprint="fp-manifest-candidate-handoff",
        metadata={"storage": "fingerprint_only"},
        discovery_only=True,
        not_source_of_truth=True,
    )


def _summary() -> AiSandboxArtifactDiscoverySummary:
    return POLICY.build_discovery_summary(_request(), (_candidate(),), (_manifest_candidate(),))


def _result(
    *,
    candidates: tuple[AiSandboxArtifactPathCandidate, ...] | None = None,
    manifest_candidates: tuple[AiSandboxArtifactManifestCandidate, ...] | None = None,
    summary: AiSandboxArtifactDiscoverySummary | None = None,
) -> AiSandboxArtifactDiscoveryResult:
    normalized_candidates = candidates or (_candidate(),)
    normalized_manifest_candidates = manifest_candidates or (_manifest_candidate(),)
    normalized_summary = summary or POLICY.build_discovery_summary(
        _request(),
        normalized_candidates,
        normalized_manifest_candidates,
    )
    result = AiSandboxArtifactDiscoveryResult.build(
        result_id="artifact-discovery-result-phase22a",
        request_id="discovery-request-phase22a",
        candidates=normalized_candidates,
        manifest_candidates=normalized_manifest_candidates,
        summary=normalized_summary,
        validation=AiSandboxArtifactDiscoveryValidationResult(
            is_valid=True,
            violations=(),
            sanitized_metadata={"storage": "fingerprint_only"},
        ),
        result_fingerprint="",
        safe_metadata={"surface": "artifact_discovery_contract"},
    )
    return AiSandboxArtifactDiscoveryResult.build(
        result_id=result.result_id,
        request_id=result.request_id,
        candidates=result.candidates,
        manifest_candidates=result.manifest_candidates,
        summary=result.summary,
        validation=result.validation,
        result_fingerprint=POLICY.compute_result_fingerprint(result),
        safe_metadata=result.safe_metadata,
    )


def _has_code(
    validation: AiSandboxArtifactDiscoveryValidationResult,
    code: AiSandboxArtifactDiscoveryViolationCode,
) -> bool:
    return any(violation.code == code for violation in validation.violations)
